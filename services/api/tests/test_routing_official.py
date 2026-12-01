import pytest

from civicfix.routing import boundary, city_geometry, resolve

def location(**kw):return dict(latitude=29.645781879176276,longitude=-82.30619912751014,confirmed=True,**kw)
def test_official_inside_outside_edge():
    assert boundary(location())=='inside'
    assert boundary(dict(latitude=30,longitude=-83))=='outside'
    city, _ = city_geometry()
    x,y=city.geoms[0].exterior.coords[0] if hasattr(city,'geoms') else city.exterior.coords[0]
    assert boundary(dict(latitude=y,longitude=x))=='boundary_uncertain'
def test_ownership_and_form_limits():
    assert resolve(location(),'pothole')['status']=='resolved'
    assert resolve(location(),'damaged_sign')['status']=='resolved'
    assert resolve(location(),'leaking_hydrant')['reason_codes']==['no_verified_online_form']
    assert resolve(location(),'broken_streetlight')['reason_codes']==['unknown_ownership']
    assert resolve(location(accuracy=100000),'pothole')['status']=='unresolved'

@pytest.mark.parametrize(('lat', 'lon', 'street', 'agency'), [
    (29.651600, -82.325009, 'S MAIN ST', 'City of Gainesville'),
    (29.645781879176276, -82.30619912751014, 'SE 7TH AVE', 'City of Gainesville'),
    (29.647029, -82.305865, 'SE 15TH ST', 'Alachua County'),
    (29.651971, -82.324493, 'E UNIVERSITY AVE', 'Florida Department of Transportation'),
])
def test_routes_to_verified_road_maintainer(lat, lon, street, agency):
    route = resolve(dict(latitude=lat, longitude=lon, confirmed=True), 'pothole')
    assert route['status'] == 'resolved'
    assert route['jurisdiction'] == agency
    assert route['road_names'] == [street]
    assert route['portal_url'].startswith('https://')

def test_off_road_and_mixed_maintenance_require_different_location_details():
    downtown = resolve(dict(latitude=29.651600, longitude=-82.324800, confirmed=True), 'pothole')
    assert downtown['status'] == 'unresolved'
    assert downtown['reason_codes'] == ['road_location_required']
    assert downtown['road_names'] == ['S MAIN ST']
    assert 'nearest cross street' in downtown['guidance']

    intersection = resolve(dict(latitude=29.651971, longitude=-82.325009, confirmed=True), 'pothole')
    assert intersection['status'] == 'unresolved'
    assert intersection['reason_codes'] == ['road_maintainer_conflict']
    assert {'S MAIN ST', 'E UNIVERSITY AVE'} <= set(intersection['road_names'])
    assert 'away from the intersection' in intersection['guidance']
    assert resolve(location(accuracy=40), 'pothole')['reason_codes'] == ['road_maintainer_conflict']
