import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
import pytest
from services.inference.manager import CATEGORIES, InferenceManager, error, validate

def test_fixture_pipeline():
    async def scenario():
        m=InferenceManager('fixture');await m.start();r=await m.analyze(b'pixels')
        assert validate('classifier',r['classifier'])['result']['predicted_category']=='pothole'
        assert validate('description',r['description'])['result']['outcome']=='supported'
        assert r['description']['metadata']['simulated'];await m.close()
    asyncio.run(scenario())

def test_inconsistent_classifier_rejected():
    r={'status':'ok','result':{'predicted_category':'damaged_sign','outcome':'supported','scores':dict(zip(CATEGORIES,[.8,.1,.2,0,.1])),'top1_margin':.6}}
    with pytest.raises(AssertionError):validate('classifier',r)

@pytest.mark.parametrize('outcome', ['supported', 'unsupported', 'unclear', 'error'])
def test_only_supported_classification_sends_pixels_to_description_worker(outcome):
    async def scenario():
        if outcome == 'error':
            classifier = error('invalid_output')
        else:
            classifier = {'status': 'ok', 'result': {
                'outcome': outcome,
                'predicted_category': 'pothole' if outcome == 'supported' else None,
                'scores': dict(zip(CATEGORIES, [.8, .1, .2, 0, .1])),
                'top1_margin': .6,
            }}
        fixture = await InferenceManager('fixture').analyze(b'pixels')
        manager = InferenceManager()
        for stage, reply in (('classifier', classifier), ('description', fixture['description'])):
            manager.states[stage] = 'ready'
            manager.workers[stage] = SimpleNamespace(
                stdin=SimpleNamespace(write=Mock(), drain=AsyncMock()),
                stdout=SimpleNamespace(readline=AsyncMock(return_value=json.dumps(reply).encode())),
            )
        stages = []
        result = await manager.analyze(b'pixels', on_stage=stages.append)
        manager.workers['classifier'].stdin.write.assert_called_once()
        description_input = manager.workers['description'].stdin.write
        if outcome == 'supported':
            description_input.assert_called_once()
            assert result['description']['status'] == 'ok'
            assert stages == ['classifier', 'description']
        else:
            description_input.assert_not_called()
            assert 'description' not in result
            assert stages == ['classifier']

    asyncio.run(scenario())

def test_supported_without_observations_rejected():
    with pytest.raises(AssertionError):validate('description',{'status':'ok','result':{'category_suggestion':'pothole','outcome':'supported','suggested_description':'A hole.','visible_observations':[],'clarification_reasons':[]}})

def test_cancellation_reaps_compute_before_return():
    import sys
    async def scenario():
        m=InferenceManager('real')
        async def no_restart(kind):m.states[kind]='unavailable'
        m._load=no_restart
        p=await asyncio.create_subprocess_exec(sys.executable,'-c','import sys,time; sys.stdin.readline(); time.sleep(300)',stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE)
        m.workers['classifier']=p;m.states={'classifier':'ready','description':'unavailable'}
        task=asyncio.create_task(m.analyze(b'pixels'))
        await asyncio.sleep(.05);await m.cancel()
        assert task.cancelled() and p.returncode is not None
        await m.close()
    asyncio.run(scenario())
