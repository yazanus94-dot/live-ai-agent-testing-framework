from src.mock_agent import get_mock_tools
from src.scenarios import ALL_SCENARIOS, ScenarioRegistry, get_scenario_count, register_all_scenarios


def test_get_mock_tools_returns_registered_tools():
    tools = get_mock_tools()
    assert isinstance(tools, dict)
    assert len(tools) >= 5


def test_register_all_scenarios_matches_count():
    registry = register_all_scenarios()
    assert get_scenario_count() == 34
    assert isinstance(registry, ScenarioRegistry)
    assert isinstance(ALL_SCENARIOS, ScenarioRegistry)
