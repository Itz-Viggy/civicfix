from io import BytesIO
import time
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from civicfix.main import create_app
from civicfix.storage import DraftRow
from civicfix.contracts import ClassifierResult,DescriptionResult

ORIGIN='http://127.0.0.1:5173'
POINT={'latitude':29.645781879176276,'longitude':-82.30619912751014,'label':'SE 7th Avenue','source':'manual'}
def jpeg(mode='RGB'):
    out=BytesIO();Image.new(mode,(60,40),'white').save(out,'PNG' if mode=='RGBA' else 'JPEG');return out.getvalue()
@pytest.fixture
def client(tmp_path):
    app=create_app(tmp_path,mode='fixture')
    with TestClient(app) as c:
        session=c.post('/api/v1/session',headers={'Origin':ORIGIN}).json()
        c.headers.update({'Origin':ORIGIN,'X-CSRF-Token':session['csrf_token']})
        yield c

def create(c):return c.post('/api/v1/drafts',json={}).json()['draft']
def mutate(c,d,path,body=None,method='post'):
    kw={'headers':{'If-Match':f'"{d["revision"]}"'}}
    if body is not None:kw['json']=body
    return getattr(c,method)(f'/api/v1/drafts/{d["id"]}'+path,**kw)
def inputs(c):
    d=create(c)
    r=c.put(f'/api/v1/drafts/{d["id"]}/photo',headers={'If-Match':f'"{d["revision"]}"'},files={'photo':('private.jpg',jpeg(),'image/jpeg')});assert r.status_code==200,r.text;d=r.json()['draft']
    d=mutate(c,d,'',{'location':POINT},'patch').json()['draft']
    return mutate(c,d,'/location/confirm',{'confirmed':True}).json()['draft']
def analyzed(c,d):
    r=mutate(c,d,'/analysis',{'acknowledged':True,'disclosure_version':'local-v1'});assert r.status_code==202,r.text
    for _ in range(60):
        d=c.get(f'/api/v1/drafts/{d["id"]}').json()['draft']
        if d['analysis']['status']!='running':return d
        time.sleep(.02)
    pytest.fail('Analysis did not finish')
def prepare(c,d):
    d=mutate(c,d,'/destination',{}).json()['draft']
    r=mutate(c,d,'/review',{'confirmed':True,'nonemergency_confirmed':True});assert r.status_code==200,r.text;d=r.json()['draft']
    r=mutate(c,d,'/prepare',{});assert r.status_code==200,r.text
    return d,r.json()

def test_complete_real_storage_flow(client):
    d=analyzed(client,inputs(client));assert d['analysis']['status']=='succeeded'
    d,p=prepare(client,d)
    assert p['destination']['status']=='resolved'
    assert 'It has not been sent to an authority.' in p['message']
    assert mutate(client,d,'/prepare',{}).json()['prepared_at']==p['prepared_at']
    assert client.get(f'/api/v1/drafts/{d["id"]}/prepared.txt').status_code==200
    assert client.get(f'/api/v1/drafts/{d["id"]}/photo/download').headers['content-type']=='image/jpeg'
    d=mutate(client,d,'',{'description':'A visible section of pavement is missing.'},'patch').json()['draft']
    assert d['prepared_revision'] is None
    assert mutate(client,d,'/prepare',{}).status_code==409

def test_pdf_download_requires_an_owned_current_preparation(client):
    d = analyzed(client, inputs(client))
    path = f'/api/v1/drafts/{d["id"]}/prepared.pdf'
    assert client.get(path).status_code == 409
    d, _ = prepare(client, d)
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers['content-type'] == 'application/pdf'
    assert response.headers['content-disposition'] == 'attachment; filename="civicfix-report.pdf"'
    assert response.headers['cache-control'] == 'no-store'
    assert response.content.startswith(b'%PDF-')
    assert b'/Subtype /Image' in response.content
    d = mutate(client, d, '', {'description': 'The issue was reviewed again.'}, 'patch').json()['draft']
    assert client.get(path).status_code == 409
    client.cookies.clear()
    assert client.get(path).status_code == 401
    client.post('/api/v1/session')
    assert client.get(path).status_code == 404

def test_ownership_csrf_and_uniform_deletion(client):
    d=inputs(client)
    assert client.patch(f'/api/v1/drafts/{d["id"]}',json={'description':'bad'},headers={'X-CSRF-Token':'bad'}).status_code==403
    assert client.post('/api/v1/drafts',json={},headers={'Origin':'https://evil.example'}).status_code==403
    old=client.cookies.get('civicfix_session');client.cookies.clear()
    assert client.get(f'/api/v1/drafts/{d["id"]}').status_code==401
    token=client.post('/api/v1/session').json()['csrf_token'];client.headers['X-CSRF-Token']=token
    assert client.get(f'/api/v1/drafts/{d["id"]}').status_code==404
    assert client.get(f'/api/v1/drafts/{d["id"]}/photo').status_code==404
    assert client.delete(f'/api/v1/drafts/{d["id"]}').status_code==204
    client.cookies.clear();client.cookies.set('civicfix_session',old)
    assert client.get(f'/api/v1/drafts/{d["id"]}').status_code==200

def test_revision_validation_and_review_bypass(client):
    d=create(client)
    assert client.patch(f'/api/v1/drafts/{d["id"]}',json={'description':'x'}).status_code==428
    assert mutate(client,d,'',{'state':'prepared'},'patch').status_code==422
    assert mutate(client,d,'',{'location':{**POINT,'confirmed':True}},'patch').status_code==422
    assert mutate(client,d,'/prepare',{}).status_code==409
    newer=mutate(client,d,'',{'description':'Draft description'},'patch').json()['draft']
    assert mutate(client,d,'',{'description':'stale'},'patch').status_code==409
    assert mutate(client,newer,'',{'description':'Draft description'},'patch').json()['draft']['revision']==newer['revision']

def test_upload_validation_preserves_previous_photo(client):
    d=inputs(client);photo=d['photo']['id']
    for raw,mime,expected in [(b'junk','image/jpeg',422),(jpeg(),'image/png',415),(b'<svg/>','image/svg+xml',415),(b'x'*(10*1024*1024+1),'image/jpeg',413)]:
        r=client.put(f'/api/v1/drafts/{d["id"]}/photo',headers={'If-Match':f'"{d["revision"]}"'},files={'photo':('bad',raw,mime)})
        assert r.status_code==expected,r.text
    assert client.get(f'/api/v1/drafts/{d["id"]}').json()['draft']['photo']['id']==photo
    r=client.put(f'/api/v1/drafts/{d["id"]}/photo',headers={'If-Match':f'"{d["revision"]}"'},files={'photo':('rgba.png',jpeg('RGBA'),'image/png')});assert r.status_code==200
    image=Image.open(BytesIO(client.get(f'/api/v1/drafts/{d["id"]}/photo').content));assert image.mode=='RGB';assert not image.getexif()

def test_manual_unresolved_and_copy(client):
    d=analyzed(client,inputs(client))
    d=mutate(client,d,'',{'category':'leaking_hydrant','description':'Water is visible beside the hydrant.','user_observations':'I saw water flowing.'},'patch').json()['draft']
    d=mutate(client,d,'/manual-resolution',{'reason':'I confirmed these details.','acknowledged':True}).json()['draft']
    d=mutate(client,d,'/destination',{}).json()['draft'];assert d['route']['status']=='unresolved'
    assert mutate(client,d,'/prepare',{}).status_code==409
    response=client.get(f'/api/v1/drafts/{d["id"]}/draft.txt');assert 'Draft — not submitted' in response.text;assert 'The reporter states: "I saw water flowing."' in response.text
    assert client.get(f'/api/v1/drafts/{d["id"]}/prepared.txt').status_code==409

def test_location_confirmation_and_accuracy_invalidation(client):
    d=inputs(client);assert d['location']['confirmed']
    d=mutate(client,d,'',{'location':{**POINT,'accuracy':100000,'source':'browser'}},'patch').json()['draft']
    assert not d['location']['confirmed'];assert not d['eligibility']['can_analyze']
    assert mutate(client,d,'/location/confirm',{'confirmed':True}).status_code==409
    r=mutate(client,d,'',{'location':{**POINT,'latitude':91}},'patch');assert r.status_code==422

def test_missing_road_data_is_a_retryable_destination_failure(client, monkeypatch, tmp_path):
    from civicfix import routing
    d = analyzed(client, inputs(client))
    routing.street_index.cache_clear()
    with monkeypatch.context() as patch:
        patch.setattr(routing, 'DATA', tmp_path)
        failed = mutate(client, d, '/destination', {})
        assert failed.is_success
        d = failed.json()['draft']
        assert d['location']['confirmed']
        assert d['route']['status'] == 'error'
        assert d['route']['reason_codes'] == ['destination_lookup_failed']
        assert d['route']['jurisdiction'] is None
        assert not d['eligibility']['can_review']
        saved = client.get(f'/api/v1/drafts/{d["id"]}').json()['draft']
        assert saved['route'] == d['route']
    resolved = mutate(client, d, '/destination', {}).json()['draft']
    assert resolved['route']['jurisdiction'] == 'City of Gainesville'
    assert resolved['eligibility']['can_review']

def test_expiry_delete_and_files(client):
    d=inputs(client);s=client.app.state.store
    with s.session() as db,db.begin():db.get(DraftRow,d['id']).expires=0
    assert client.get(f'/api/v1/drafts/{d["id"]}').status_code==404
    client.portal.call(client.app.state.cleanup)
    assert list(s.photos.iterdir())==[]
    assert client.delete(f'/api/v1/drafts/{d["id"]}').status_code==204

def test_restart_persistence(tmp_path):
    with TestClient(create_app(tmp_path,mode='fixture')) as c:
        session=c.post('/api/v1/session',headers={'Origin':ORIGIN}).json();c.headers.update({'Origin':ORIGIN,'X-CSRF-Token':session['csrf_token']});d=inputs(c);cookie=c.cookies.get('civicfix_session')
    with TestClient(create_app(tmp_path,mode='fixture')) as c:
        c.cookies.set('civicfix_session',cookie)
        assert c.get(f'/api/v1/drafts/{d["id"]}').json()['draft']['photo']['id']==d['photo']['id']

def test_model_contracts():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):ClassifierResult(predicted_category='pothole',scores={x:.2 for x in ['pothole']},top1_margin=0)
    with pytest.raises(ValidationError):DescriptionResult(category_suggestion='pothole',outcome='supported',visible_observations=[],suggested_description='There is damage.',clarification_reasons=[])

class ControlledManager:
    def __init__(self):
        import threading
        self.release=threading.Event();self.cancelled=False
    async def start(self):pass
    async def close(self):pass
    def capabilities(self):return {'simulated':True,'classifier':{'status':'ready'},'description':{'status':'ready'}}
    async def cancel(self):self.cancelled=True;self.release.set()
    async def analyze(self,image_bytes,on_stage=None):
        import asyncio
        from services.inference.manager import InferenceManager
        while not self.release.is_set():await asyncio.sleep(.01)
        m=InferenceManager('fixture');return await m.analyze(image_bytes,on_stage)

def controlled(tmp_path):
    manager=ControlledManager();app=create_app(tmp_path,mode='fixture',manager=manager)
    c=TestClient(app);c.__enter__()
    token=c.post('/api/v1/session',headers={'Origin':ORIGIN}).json()['csrf_token']
    c.headers.update({'Origin':ORIGIN,'X-CSRF-Token':token})
    return c,manager

def test_job_busy_cancel_delete_and_no_resurrection(tmp_path):
    c,m=controlled(tmp_path)
    try:
        d=inputs(c);r=mutate(c,d,'/analysis',{'acknowledged':True,'disclosure_version':'local-v1'});assert r.status_code==202;d=r.json()['draft'];job=r.json()['job']
        path = feedback_url(d)
        assert c.get(path).json() == {
            'job_id': job['id'], 'classification': 'unavailable', 'description': 'unavailable', 'experience': 'open',
        }
        vote = {'kind': 'classification', 'job_id': job['id'], 'verdict': 'correct'}
        assert c.post(path, json=vote).json()['error']['code'] == 'feedback_unavailable'
        assert mutate(c,d,'/analysis',{'acknowledged':True,'disclosure_version':'local-v1'}).status_code==409
        other=inputs(c);assert mutate(c,other,'/analysis',{'acknowledged':True,'disclosure_version':'local-v1'}).status_code==429
        assert c.delete(f'/api/v1/drafts/{d["id"]}').status_code==204;assert m.cancelled
        time.sleep(.2)
        assert c.get(f'/api/v1/drafts/{d["id"]}').status_code==404
        assert c.get(f'/api/v1/drafts/{d["id"]}/analysis/{job["id"]}').status_code==404
    finally:c.__exit__(None,None,None)

def test_pending_location_and_user_edits_are_preserved(tmp_path):
    c,m=controlled(tmp_path)
    try:
        d=inputs(c);r=mutate(c,d,'/analysis',{'acknowledged':True,'disclosure_version':'local-v1'});d=r.json()['draft']
        d=mutate(c,d,'',{'location':{**POINT,'label':'Corrected location label'},'description':'My own factual description.'},'patch').json()['draft']
        m.release.set()
        for _ in range(60):
            d=c.get(f'/api/v1/drafts/{d["id"]}').json()['draft']
            if d['analysis']['status']!='running':break
            time.sleep(.02)
        assert d['analysis']['status']=='succeeded'
        assert d['description']=='My own factual description.'
        assert not d['location']['confirmed']
    finally:c.__exit__(None,None,None)

def test_invalid_model_output_requires_manual_completion(tmp_path):
    class Invalid(ControlledManager):
        async def analyze(self,*args,**kwargs):return {'classifier':{'status':'ok','result':{'predicted_category':'invented'}},'description':{'status':'error','error':{'code':'timeout','message':'Timed out'}}}
    with TestClient(create_app(tmp_path,mode='fixture',manager=Invalid())) as c:
        token=c.post('/api/v1/session',headers={'Origin':ORIGIN}).json()['csrf_token'];c.headers.update({'Origin':ORIGIN,'X-CSRF-Token':token})
        d=analyzed(c,inputs(c));assert d['analysis']['status']=='failed';assert d['analysis']['classifier']['error']['code']=='invalid_output';assert not d['eligibility']['can_review']
        d=mutate(c,d,'',{'category':'pothole','description':'A section of pavement is missing.'},'patch').json()['draft']
        d=mutate(c,d,'/manual-resolution',{'reason':'I checked the photo and corrected the fields.','acknowledged':True}).json()['draft']
        d,p=prepare(c,d);assert p['field_sources']=={'category':'user','description':'user'}

def test_manual_completion_cannot_skip_ready_models(client):
    d=inputs(client)
    d=mutate(client,d,'',{'category':'pothole','description':'Pavement is missing.'},'patch').json()['draft']
    r=mutate(client,d,'/manual-resolution',{'reason':'I inspected it.','acknowledged':True})
    assert r.status_code==409 and r.json()['error']['code']=='analysis_attempt_required'

@pytest.mark.parametrize('outcome', ['unsupported', 'unclear'])
def test_classification_rejection_blocks_report_until_replacement(tmp_path, outcome):
    from services.inference.manager import InferenceManager

    class RejectOnce(InferenceManager):
        async def analyze(self, image, on_stage=None):
            result = await super().analyze(image, on_stage)
            if not getattr(self, 'rejected', False):
                self.rejected = True
                result['classifier']['result'].update(outcome=outcome, predicted_category=None)
                result.pop('description')
            return result

    with TestClient(create_app(tmp_path, mode='fixture', manager=RejectOnce('fixture'))) as c:
        token = c.post('/api/v1/session', headers={'Origin': ORIGIN}).json()['csrf_token']
        c.headers.update({'Origin': ORIGIN, 'X-CSRF-Token': token})
        d = analyzed(c, inputs(c))
        code = f'classification_{outcome}'
        assert d['analysis']['status'] == 'rejected'
        assert d['analysis']['reason_codes'] == [code]
        assert d['analysis']['description'] is None
        assert d['category'] is None and d['description'] == ''
        assert not any(d['eligibility'][key] for key in ('can_analyze','can_review','can_prepare'))
        path = f'/api/v1/drafts/{d["id"]}'
        job = c.get(f'{path}/analysis/{d["analysis"]["job_id"]}').json()['job']
        assert job['status'] == 'rejected' and job['description'] is None
        assert c.get(f'{path}/draft.txt').json()['error']['code'] == 'photo_rejected'
        assert mutate(c, d, '/analysis', {'acknowledged':True,'disclosure_version':'local-v1'}).status_code == 409
        d = mutate(c, d, '', {'category':'pothole','description':'Pavement is missing.'}, 'patch').json()['draft']
        d = mutate(c, d, '/destination', {}).json()['draft']
        assert d['route']['status'] == 'resolved'
        manual = mutate(c, d, '/manual-resolution', {'reason':'I checked.','acknowledged':True})
        assert manual.status_code == 409 and manual.json()['error']['code'] == 'photo_rejected'
        assert code in mutate(c, d, '/review', {'confirmed':True,'nonemergency_confirmed':True}).json()['error']['reason_codes']
        assert code in mutate(c, d, '/prepare', {}).json()['error']['reason_codes']

        replacement = c.put(f'{path}/photo', headers={'If-Match': f'"{d["revision"]}"'},
                            files={'photo': ('replacement.png', jpeg('RGBA'), 'image/png')})
        assert replacement.is_success
        d = analyzed(c, replacement.json()['draft'])
        assert d['analysis']['status'] == 'succeeded'
        assert prepare(c, d)[1]['category'] == 'pothole'

def test_failed_physical_delete_still_revokes_access(client,monkeypatch):
    from pathlib import Path
    d=inputs(client);photos=client.app.state.store.photos
    original=Path.unlink
    def failing(path,*args,**kwargs):
        if path.parent==photos:raise PermissionError('simulated private file lock')
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'unlink',failing)
    assert client.delete(f'/api/v1/drafts/{d["id"]}').status_code==204
    assert client.get(f'/api/v1/drafts/{d["id"]}/photo').status_code==404
    assert client.get('/api/v1/health/live').json()['cleanup_issue']
    monkeypatch.setattr(Path,'unlink',original)
    client.portal.call(client.app.state.cleanup)
    assert not list(photos.iterdir())

def test_extra_multipart_is_safe_error(client):
    d=create(client)
    r=client.put(f'/api/v1/drafts/{d["id"]}/photo',headers={'If-Match':f'"{d["revision"]}"'},files=[('photo',('one.jpg',jpeg(),'image/jpeg')),('photo',('two.jpg',jpeg(),'image/jpeg'))])
    assert r.status_code==400
    assert r.json()['error']['code']=='invalid_request'

def test_expired_pending_job_cannot_commit(tmp_path):
    c,m=controlled(tmp_path)
    try:
        d=inputs(c);r=mutate(c,d,'/analysis',{'acknowledged':True,'disclosure_version':'local-v1'});assert r.status_code==202
        with c.app.state.store.session() as db,db.begin():db.get(DraftRow,d['id']).expires=0
        m.release.set();time.sleep(.2)
        assert c.get(f'/api/v1/drafts/{d["id"]}').status_code==404
        c.portal.call(c.app.state.cleanup)
        assert not list(c.app.state.store.photos.iterdir())
    finally:c.__exit__(None,None,None)

def test_restart_marks_running_analysis_interrupted(tmp_path):
    import json
    from civicfix.storage import JobRow
    with TestClient(create_app(tmp_path,mode='fixture')) as c:
        token=c.post('/api/v1/session',headers={'Origin':ORIGIN}).json()['csrf_token']
        c.headers.update({'Origin':ORIGIN,'X-CSRF-Token':token})
        d=inputs(c);cookie=c.cookies.get('civicfix_session')
        with c.app.state.store.session() as db,db.begin():
            row=db.get(DraftRow,d['id']);value=json.loads(row.content)
            value['analysis']={'status':'running','job_id':'interrupted-job'}
            row.content=json.dumps(value)
            db.add(JobRow(id='interrupted-job',draft_id=d['id'],content=json.dumps({'status':'running'})))
    with TestClient(create_app(tmp_path,mode='fixture')) as c:
        c.cookies.set('civicfix_session',cookie)
        restored=c.get(f'/api/v1/drafts/{d["id"]}').json()['draft']
        assert restored['analysis']['status']=='interrupted'
        assert restored['analysis']['reason_codes']==['analysis_interrupted']
        assert not restored['eligibility']['can_prepare']


@pytest.mark.parametrize('case', ['real', 'fixture', 'invalid', 'cancelled'])
def test_prediction_metrics_only_count_committed_real_classifications(tmp_path, case):
    import asyncio
    from prometheus_client.parser import text_string_to_metric_families
    from civicfix.contracts import CATEGORIES

    class Clip(ControlledManager):
        async def analyze(self, image, on_stage=None):
            while not self.release.is_set():
                await asyncio.sleep(.01)
            return {
                'classifier': {
                    'status': 'ok',
                    'result': {
                        'predicted_category': 'pothole' if case != 'invalid' else 'invented',
                        'scores': {c: .5 if c == 'pothole' else 0 for c in CATEGORIES},
                        'top1_margin': .5,
                    },
                    'metadata': {'adapter': 'openclip_local', 'simulated': False, 'duration_seconds': .25},
                },
                'description': {'status': 'error', 'error': {'code': 'model_unavailable'}},
            }

    manager = Clip()
    mode = 'fixture' if case == 'fixture' else 'real'
    with TestClient(create_app(tmp_path, mode=mode, manager=manager)) as c:
        token = c.post('/api/v1/session', headers={'Origin': ORIGIN}).json()['csrf_token']
        c.headers.update({'Origin': ORIGIN, 'X-CSRF-Token': token})
        draft = inputs(c)
        request = {'acknowledged': True, 'disclosure_version': 'local-v1'}
        response = mutate(c, draft, '/analysis', request)
        assert response.status_code == 202
        assert mutate(c, draft, '/analysis', request).status_code == 409
        if case == 'cancelled':
            job = response.json()['job']['id']
            assert mutate(c, response.json()['draft'], f'/analysis/{job}/cancel', {}).is_success
        manager.release.set()
        for _ in range(60):
            current = c.get(f"/api/v1/drafts/{draft['id']}").json()['draft']
            if current['analysis']['status'] != 'running':
                break
            time.sleep(.02)
        assert current['analysis']['status'] != 'running'
        if case == 'real':
            assert current['analysis']['reason_codes'] == ['description_failed']
            assert mutate(c, current, '', {'category': 'damaged_sign'}, 'patch').is_success
        c.get(f"/api/v1/drafts/{draft['id']}")

        def scrape():
            response = c.get('/metrics', headers={'Host': 'app:8000'})
            assert response.is_success
            return [s for m in text_string_to_metric_families(response.text) for s in m.samples]

        samples = scrape()
        assert scrape() == samples
        assert c.get('/api/v1/health/live', headers={'Host': 'app:8000'}).status_code == 403
        assert c.post('/metrics', headers={'Host': 'app:8000'}).status_code == 403
        assert c.get('/metrics', headers={'Host': 'example.net'}).status_code == 403
        expected = int(case == 'real')
        assert {s.labels['category']: s.value for s in samples
                if s.name == 'civicfix_classification_predictions_total'} == {
                    c: expected if c == 'pothole' else 0 for c in CATEGORIES
                }
        histogram = {s.name: s.value for s in samples if not s.labels}
        assert histogram == {
            'civicfix_classification_duration_seconds_count': expected,
            'civicfix_classification_duration_seconds_sum': .25 * expected,
        }


def feedback_url(draft):
    return f'/api/v1/drafts/{draft["id"]}/feedback'


def test_feedback_votes_track_the_original_job(client):
    d = analyzed(client, inputs(client))
    job_id = d['analysis']['job_id']
    url = feedback_url(d)
    assert client.get(url).json() == {
        'job_id': job_id, 'classification': 'open', 'description': 'open', 'experience': 'open',
    }

    d = mutate(client, d, '', {'category': 'damaged_sign'}, 'patch').json()['draft']
    vote = {'kind': 'classification', 'job_id': job_id, 'verdict': 'incorrect', 'suggested_category': 'damaged_sign'}
    first = client.post(url, json=vote)
    assert first.status_code == 201 and first.json()['classification'] == 'submitted', first.text
    assert client.post(url, json=vote).status_code == 200
    assert client.post(url, json={**vote, 'suggested_category': 'leaking_hydrant'}).json()['error']['code'] == 'feedback_already_submitted'
    assert client.post(url, json={'kind': 'description', 'job_id': job_id, 'verdict': 'helpful'}).status_code == 201
    assert client.get(f'/api/v1/drafts/{d["id"]}').json()['draft'] == d

    from sqlalchemy import select
    from civicfix.storage import FeedbackRow
    with client.app.state.store.session() as db:
        stored = db.scalar(select(FeedbackRow).where(FeedbackRow.kind == 'classification'))
        assert (stored.predicted_category, stored.suggested_category, stored.model_id, stored.simulated) == (
            'pothole', 'damaged_sign', 'fixtures-v1', True,
        )

    next_run = analyzed(client, d)
    expired_vote = client.post(url, json=vote)
    assert expired_vote.status_code == 409 and expired_vote.json()['error']['code'] == 'feedback_target_changed'
    assert client.get(url).json()['classification'] == 'open'
    next_vote = {**vote, 'job_id': next_run['analysis']['job_id']}
    assert client.post(url, json=next_vote).status_code == 201
    assert client.get(url).json()['description'] == 'open'


def test_feedback_validation_ownership_and_request_limits(client):
    draft = analyzed(client, inputs(client))
    url = feedback_url(draft)
    classification = {'kind': 'classification', 'job_id': draft['analysis']['job_id'], 'verdict': 'incorrect'}
    for invalid in (
        {**classification, 'suggested_category': 'pothole'},
        {**classification, 'suggested_category': 'unsupported'},
        {**classification, 'verdict': 'correct', 'suggested_category': 'damaged_sign'},
        {**classification, 'predicted_category': 'damaged_sign'},
        {'kind': 'description', 'job_id': classification['job_id'], 'verdict': 'correct'},
        {'kind': 'experience', 'rating': True},
        {'kind': 'experience', 'rating': 6},
        {'kind': 'experience', 'rating': '5'},
        {'kind': 'experience', 'rating': 5, 'comment': 'a' * 501},
        {'kind': 'experience', 'rating': 5, 'job_id': classification['job_id']},
    ):
        assert client.post(url, json=invalid).status_code == 422, invalid
    assert client.post(url, json={'kind': 'experience', 'rating': 5, 'comment': 'a' * 8192}).status_code == 413
    assert client.post(url, content=iter([b' ' * 4096, b' ' * 4096, b' '])).status_code == 413

    assert client.post(url, json=classification, headers={'X-CSRF-Token': 'wrong'}).status_code == 403
    assert client.post(url, json=classification, headers={'Origin': 'https://example.org'}).status_code == 403
    empty_url = feedback_url(create(client))
    assert client.get(empty_url).json()['classification'] == 'unavailable'
    assert client.post(empty_url, json=classification).status_code == 409

    client.cookies.clear()
    assert client.get(url).status_code == 401
    assert client.post(url, json=classification).status_code == 401
    client.headers['X-CSRF-Token'] = client.post('/api/v1/session').json()['csrf_token']
    assert client.get(url).status_code == 404
    assert client.post(url, json=classification).status_code == 404


def test_feedback_concurrent_retry_and_quota_reset(client):
    from concurrent.futures import ThreadPoolExecutor

    first_time = time.time()
    client.app.state.clock = lambda: first_time
    initial_url = feedback_url(create(client))
    rating = {'kind': 'experience', 'rating': 4, 'comment': '  Text is easy to copy.  '}
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda _: client.post(initial_url, json=rating).status_code, range(2)))
    assert sorted(codes) == [200, 201]

    client.app.state.clock = lambda: first_time + 30
    for _ in range(19):
        assert client.post(feedback_url(create(client)), json=rating).status_code == 201

    blocked_url = feedback_url(create(client))
    blocked = client.post(blocked_url, json=rating)
    assert blocked.status_code == 429 and blocked.headers['Retry-After'] == '86370'
    assert client.post(initial_url, json={**rating, 'comment': rating['comment'].strip()}).status_code == 200
    assert client.get(blocked_url).json()['experience'] == 'open'

    client.app.state.clock = lambda: first_time + 86400
    assert client.post(blocked_url, json=rating).status_code == 201


def feedback_metric(client, name, **labels):
    from prometheus_client.parser import text_string_to_metric_families
    metrics = client.get('/metrics').text
    return next(sample.value for family in text_string_to_metric_families(metrics)
                for sample in family.samples
                if sample.name == f'civicfix_feedback_{name}' and sample.labels == labels)


@pytest.mark.parametrize('description_text', [None, '', 'A hole is visible in the street.'])
def test_feedback_stage_eligibility_and_metrics(tmp_path, description_text):
    from services.inference.manager import InferenceManager

    class Results(ControlledManager):
        async def analyze(self, image, on_stage=None):
            result = await InferenceManager('fixture').analyze(image, on_stage)
            result['classifier']['metadata'] = {'simulated': False, 'model_id': 'CLIP'}
            if description_text is None:
                result['description'] = {'status': 'error', 'error': {'code': 'model_unavailable'}}
            else:
                result['description']['metadata'] = {'simulated': False, 'model_id': 'Qwen'}
                data = result['description']['result']
                data['suggested_description'] = description_text
                if not description_text:
                    data.update(outcome='unclear', category_suggestion=None,
                                clarification_reasons=[{'code': 'insufficient_visual_evidence'}])
            return result

    with TestClient(create_app(tmp_path, mode='real', manager=Results())) as c:
        token = c.post('/api/v1/session', headers={'Origin': ORIGIN}).json()['csrf_token']
        c.headers.update({'Origin': ORIGIN, 'X-CSRF-Token': token})
        d = analyzed(c, inputs(c))
        url = feedback_url(d)
        job_id = d['analysis']['job_id']
        result = c.get(url).json()
        assert result['classification'] == 'open'
        assert result['description'] == ('open' if description_text else 'unavailable')
        v = {'kind': 'classification', 'job_id': job_id, 'verdict': 'incorrect', 'suggested_category': 'damaged_sign'}
        assert c.post(url, json=v).status_code == 201
        description = c.post(url, json={'kind': 'description', 'job_id': job_id, 'verdict': 'inaccurate'})
        assert description.status_code == (201 if description_text else 409)
        assert c.post(url, json={'kind': 'experience', 'rating': 5, 'comment': 'Private test comment'}).status_code == 201
        assert feedback_metric(c, 'classification_votes', verdict='incorrect', predicted_category='pothole') == 1
        assert feedback_metric(c, 'classification_corrections', predicted_category='pothole', suggested_category='damaged_sign') == 1
        assert feedback_metric(c, 'description_votes', verdict='inaccurate') == bool(description_text)
        assert feedback_metric(c, 'experience_ratings', rating='5') == 1
        assert 'Private test comment' not in c.get('/metrics').text


@pytest.mark.parametrize('disposition', ['clear', 'expire'])
def test_feedback_upgrade_persistence_and_retention(tmp_path, disposition):
    import json
    import os
    from pathlib import Path
    import sqlite3
    import subprocess
    import sys

    from sqlalchemy import select
    from civicfix.feedback import FEEDBACK_RETENTION
    from civicfix.storage import FeedbackRow, SessionRow

    # Use the pre-feature schema to exercise the existing-volume upgrade path.
    path = tmp_path / 'civicfix.sqlite3'
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY);
            INSERT INTO alembic_version VALUES ('0002');
            CREATE TABLE sessions (id VARCHAR PRIMARY KEY, csrf VARCHAR NOT NULL, expires FLOAT NOT NULL);
            INSERT INTO sessions VALUES ('previous', 'previous-csrf', 9999999999);
            CREATE TABLE drafts (id VARCHAR PRIMARY KEY, owner VARCHAR NOT NULL REFERENCES sessions(id),
                                 expires FLOAT NOT NULL, content TEXT NOT NULL);
            CREATE TABLE photos (id VARCHAR PRIMARY KEY, draft_id VARCHAR NOT NULL REFERENCES drafts(id), key VARCHAR NOT NULL);
            CREATE TABLE analysis_jobs (id VARCHAR PRIMARY KEY, draft_id VARCHAR NOT NULL REFERENCES drafts(id), content TEXT NOT NULL);
        """)

    class Results(ControlledManager):
        async def analyze(self, image, on_stage=None):
            from services.inference.manager import InferenceManager
            result = await InferenceManager('fixture').analyze(image, on_stage)
            result['classifier']['metadata']['simulated'] = False
            return result

    mode = 'real' if disposition == 'clear' else 'fixture'
    first_time = time.time()
    app = create_app(tmp_path, mode=mode, manager=Results())
    app.state.clock = lambda: first_time
    with TestClient(app) as c:
        with app.state.store.session() as db:
            assert db.get(SessionRow, 'previous').feedback_count == 0
        token = c.post('/api/v1/session', headers={'Origin': ORIGIN}).json()['csrf_token']
        headers = {'Origin': ORIGIN, 'X-CSRF-Token': token}
        c.headers.update(headers)
        cookie = c.cookies['civicfix_session']
        d = analyzed(c, inputs(c))
        url = feedback_url(d)
        vote = {'kind': 'classification', 'job_id': d['analysis']['job_id'], 'verdict': 'correct'}
        rating = {'kind': 'experience', 'rating': 5, 'comment': 'A useful feature.\nThanks!'}
        for payload in (vote, rating):
            assert c.post(url, json=payload).status_code == 201

    restarted = create_app(tmp_path, mode=mode, manager=Results())
    restarted.state.clock = lambda: first_time
    with TestClient(restarted) as c:
        c.headers.update(headers)
        c.cookies.set('civicfix_session', cookie)
        assert c.get(url).json()['experience'] == 'submitted'
        assert c.post(url, json=vote).status_code == 200
        assert feedback_metric(c, 'experience_ratings', rating='5') == (mode == 'real')
        assert feedback_metric(c, 'classification_votes', verdict='correct', predicted_category='pothole') == (mode == 'real')

        if disposition == 'clear':
            assert c.delete(f'/api/v1/drafts/{d["id"]}').status_code == 204
        else:
            restarted.state.clock = lambda: first_time + 86400
            c.portal.call(restarted.state.cleanup)
        with restarted.state.store.session() as db:
            rows = db.scalars(select(FeedbackRow)).all()
            assert len(rows) == 2
            assert all(row.draft_id is None and row.job_id is None for row in rows)
        assert c.get(url).status_code in (401, 404)

        script = Path(__file__).resolve().parents[3] / 'scripts' / 'review_feedback.py'
        output = subprocess.check_output([sys.executable, str(script)], text=True,
                                         env={**os.environ, 'CIVICFIX_DATA_DIR': str(tmp_path)})
        if mode == 'real':
            record = json.loads(output)
            assert set(record) == {'date', 'rating', 'comment'}
            assert record['comment'] == rating['comment']
        else:
            assert output == ''

        restarted.state.clock = lambda: first_time + FEEDBACK_RETENTION
        assert feedback_metric(c, 'experience_ratings', rating='5') == 0
        c.portal.call(restarted.state.cleanup)
        with restarted.state.store.session() as db:
            assert db.scalars(select(FeedbackRow)).all() == []


@pytest.mark.parametrize('category', ['pothole', 'broken_streetlight', 'damaged_sign', 'leaking_hydrant', 'illegal_dumping'])
@pytest.mark.parametrize('words,sentences,valid', [(40, 3, True), (100, 5, True), (120, 5, True), (121, 5, False), (60, 6, False), (3, 1, True)])
def test_description_validator_limits_agree(category, words, sentences, valid):
    from pydantic import ValidationError
    from services.inference.manager import validate
    chunks = [words // sentences + (i < words % sentences) for i in range(sentences)]
    description = ' '.join(' '.join(['visible'] * n) + '.' for n in chunks)
    result = dict(category_suggestion=category, outcome='supported', visible_observations=['A visible condition.'],
                  suggested_description=description, clarification_reasons=[])
    if valid:
        assert validate('description', {'status': 'ok', 'result': result})['result'] == result
        assert DescriptionResult.model_validate(result).suggested_description == description
    else:
        with pytest.raises(AssertionError):
            validate('description', {'status': 'ok', 'result': result})
        with pytest.raises(ValidationError):
            DescriptionResult.model_validate(result)


@pytest.mark.parametrize('outcome,category,reasons,valid', [
    ('supported', 'pothole', [], True),
    ('supported', 'pothole', [{'code': 'other_uncertainty'}], False),
    ('unclear', None, [{'code': 'poor_image_quality'}], True),
    ('unclear', None, [], False),
    ('unsupported', None, [{'code': 'no_supported_issue'}], True),
    ('unsupported', 'pothole', [{'code': 'no_supported_issue'}], False),
])
def test_richer_descriptions_keep_uncertainty_contract(outcome, category, reasons, valid):
    from pydantic import ValidationError
    from services.inference.manager import validate
    result = dict(category_suggestion=category, outcome=outcome, visible_observations=['Pavement is visible.'],
                  suggested_description='Pavement is visible. The condition is indistinct. Further detail cannot be established.',
                  clarification_reasons=reasons)
    if valid:
        validate('description', {'status': 'ok', 'result': result})
        DescriptionResult.model_validate(result)
    else:
        with pytest.raises(AssertionError):
            validate('description', {'status': 'ok', 'result': result})
        with pytest.raises(ValidationError):
            DescriptionResult.model_validate(result)


@pytest.mark.parametrize('notes', ['', '   ', 'This is a leaking hydrant, not a pothole. It has leaked for weeks.'])
def test_observations_compose_once_without_inference_or_changing_suggestions(client, monkeypatch, notes):
    from civicfix.report_text import compose_report
    manager = client.app.state.manager
    analyze = manager.analyze
    calls = []

    async def counted(image_bytes, on_stage=None):
        calls.append(image_bytes)
        return await analyze(image_bytes, on_stage)

    monkeypatch.setattr(manager, 'analyze', counted)
    d = analyzed(client, inputs(client))
    original = d['analysis']
    description = d['description']
    d = mutate(client, d, '', {'user_observations': notes}, 'patch').json()['draft']
    assert d['category'] == 'pothole'
    assert d['description'] == description
    assert d['analysis'] == original
    draft_text = client.get(f'/api/v1/drafts/{d["id"]}/draft.txt').text
    d, prepared = prepare(client, d)
    exported = client.get(f'/api/v1/drafts/{d["id"]}/prepared.txt').text
    for report in (draft_text, prepared['report_text'], exported):
        assert compose_report(description, notes, d['location']) in report
        assert report.count('The reporter states:') == bool(notes.strip())
        if notes.strip():
            assert report.count(notes) == 1
    assert len(calls) == 1
    assert prepared['description'] == description
    assert prepared['user_observations'] == notes.strip()

    # A later observation edit invalidates preparation without rerunning Qwen.
    d = client.get(f'/api/v1/drafts/{d["id"]}').json()['draft']
    d = mutate(client, d, '', {'user_observations': 'Updated observation.'}, 'patch').json()['draft']
    assert d['prepared_revision'] is None and d['review_revision'] is None
    assert client.get(f'/api/v1/drafts/{d["id"]}/prepared.txt').status_code == 409
    assert len(calls) == 1
    assert d['description'] == description and d['analysis'] == original


def test_pdf_composes_attributed_observations_once(client, monkeypatch):
    from civicfix import report_pdf
    from civicfix.report_text import compose_report
    d = analyzed(client, inputs(client))
    notes = 'I saw water here. <b>This is unverified reporter text.</b>'
    d = mutate(client, d, '', {'user_observations': notes}, 'patch').json()['draft']
    d, _ = prepare(client, d)
    rendered = []
    paragraph = report_pdf.paragraph

    def capture(value, *args, **kwargs):
        rendered.append(value)
        return paragraph(value, *args, **kwargs)

    monkeypatch.setattr(report_pdf, 'paragraph', capture)
    pdf = client.get(f'/api/v1/drafts/{d["id"]}/prepared.pdf')
    assert pdf.content.startswith(b'%PDF-')
    assert rendered.count(compose_report(d['description'], notes, d['location'])) == 1
    assert sum(value.count(notes) for value in rendered) == 1
    assert 'REPORTED OBSERVATIONS' not in rendered


def test_saved_description_survives_reanalysis_with_new_observations(client):
    d = analyzed(client, inputs(client))
    original = d['analysis']['description']['result']['suggested_description']
    correction = 'My corrected description of the visible pavement.'
    d = mutate(client, d, '', {'description': correction, 'user_observations': 'I saw this yesterday.'}, 'patch').json()['draft']
    d = analyzed(client, d)
    assert d['description'] == correction
    assert d['field_sources']['description'] == 'user'
    assert d['analysis']['description']['result']['suggested_description'] == original
    assert d['user_observations'] == 'I saw this yesterday.'


def test_richer_description_preserves_category_disagreement(tmp_path):
    class Disagreement(ControlledManager):
        async def analyze(self, *args, **kwargs):
            from services.inference.manager import InferenceManager
            result = await InferenceManager('fixture').analyze(b'pixels')
            result['description']['result'].update(
                category_suggestion='damaged_sign',
                suggested_description='A sign is tilted beside the road. Its panel rests on the grass. A fence is visible behind it.')
            return result

    with TestClient(create_app(tmp_path, mode='fixture', manager=Disagreement())) as c:
        token = c.post('/api/v1/session', headers={'Origin': ORIGIN}).json()['csrf_token']
        c.headers.update({'Origin': ORIGIN, 'X-CSRF-Token': token})
        d = analyzed(c, inputs(c))
        assert 'category_disagreement' in d['analysis']['reason_codes']
        assert not d['eligibility']['can_review']
        assert mutate(c, d, '/prepare', {}).status_code == 409


@pytest.mark.parametrize('location', [None, {'label': 'SE 7th Avenue', 'confirmed': False}, {'label': 'SE 7th Avenue'}, {'label': '', 'confirmed': True}, {'label': ' SE 7th Avenue ', 'confirmed': True}])
def test_confirmed_location_composition_is_literal_and_does_not_change_inputs(location):
    from copy import deepcopy
    from civicfix.report_text import compose_report
    original = deepcopy(location)
    description = 'A depression contains loose asphalt.'
    observations = 'It is next to the library entrance.'
    body = description + '\n\nThe reporter states: "' + observations + '"'
    expected = 'At SE 7th Avenue: ' + body if location and location.get('confirmed') and location['label'].strip() else body
    assert compose_report(description, observations, location) == expected
    assert compose_report('', '', location) == ''
    assert location == original


def test_location_corrections_update_report_without_changing_description_or_running_inference(client, monkeypatch):
    from unittest.mock import AsyncMock
    manager = client.app.state.manager
    spy = AsyncMock(wraps=manager.analyze)
    monkeypatch.setattr(manager, 'analyze', spy)
    d = analyzed(client, inputs(client))
    original = d['analysis']
    description = 'My description of the damaged pavement.'
    notes = 'It is next to the library entrance.'
    d = mutate(client, d, '', {'description': description, 'user_observations': notes}, 'patch').json()['draft']
    new_location = {**POINT, 'label': 'SE 7th Avenue beside the library'}
    d = mutate(client, d, '', {'location': new_location}, 'patch').json()['draft']
    assert not d['location']['confirmed']
    exported = client.get(f'/api/v1/drafts/{d["id"]}/draft.txt').text
    assert 'At SE 7th Avenue beside the library:' not in exported
    d = mutate(client, d, '/location/confirm', {'confirmed': True}).json()['draft']
    d, prepared = prepare(client, d)
    assert f'At SE 7th Avenue beside the library: {description}' in prepared['report_text']
    assert prepared['report_text'].count(notes) == 1
    assert d['description'] == description
    assert d['field_sources']['description'] == 'user'
    assert d['analysis'] == original
    assert spy.call_count == 1
