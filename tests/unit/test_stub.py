from custom_components.i3x_gateway.data_sources.stub import StubDataSource


def test_stub_instantiation():
    """All 14 abstract methods implemented — ABC would raise TypeError otherwise."""
    stub = StubDataSource()
    assert isinstance(stub, StubDataSource)


def test_start_with_no_callback():
    stub = StubDataSource()
    stub.start(None)


def test_start_with_callback():
    stub = StubDataSource()
    stub.start(lambda inst, val: None)


def test_stop():
    stub = StubDataSource()
    stub.stop()


def test_get_namespaces_returns_empty_list():
    assert StubDataSource().get_namespaces() == []


def test_get_object_types_returns_empty_list():
    stub = StubDataSource()
    assert stub.get_object_types() == []
    assert stub.get_object_types("ha") == []


def test_get_object_type_by_id_returns_none():
    assert StubDataSource().get_object_type_by_id("ha.light") is None


def test_get_relationship_types_returns_empty_list():
    stub = StubDataSource()
    assert stub.get_relationship_types() == []
    assert stub.get_relationship_types("ha") == []


def test_get_relationship_type_by_id_returns_none():
    assert StubDataSource().get_relationship_type_by_id("ha.controls") is None


def test_get_instances_returns_empty_list():
    stub = StubDataSource()
    assert stub.get_instances() == []
    assert stub.get_instances("ha.light") == []
    assert stub.get_instances(root=True) == []


def test_get_instance_by_id_returns_none():
    assert StubDataSource().get_instance_by_id("ha.light.living_room") is None


def test_get_instance_values_by_id_returns_none():
    stub = StubDataSource()
    assert stub.get_instance_values_by_id("ha.light.living_room") is None
    result = stub.get_instance_values_by_id("ha.light.living_room", maxDepth=0, returnHistory=True)
    assert result is None


def test_get_related_instances_returns_empty_list():
    stub = StubDataSource()
    assert stub.get_related_instances("ha.light.living_room") == []
    assert stub.get_related_instances("ha.light.living_room", "HasComponent") == []


def test_update_instance_value_returns_not_supported():
    result = StubDataSource().update_instance_value("ha.light.living_room", True)
    assert isinstance(result, dict)
    assert result["error"] == "not_supported"
    assert "message" in result


def test_get_all_instances_returns_empty_list():
    assert StubDataSource().get_all_instances() == []


def test_get_instance_extra_attributes_returns_empty_dict():
    result = StubDataSource().get_instance_extra_attributes("ha.light.living_room")
    assert result == {}
