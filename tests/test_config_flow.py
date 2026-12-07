"""Tests for config-flow form serialisation."""

import importlib
import sys
from pathlib import Path

from homeassistant.helpers import config_validation as cv
from voluptuous_serialize import convert

sys.path.insert(0, str(Path(__file__).parents[1]))
config_flow = importlib.import_module(
    "custom_components.sourdough_manager.config_flow"
)


def test_user_form_schema_serialises():
    """The add-integration form can be sent to the frontend."""
    converted = convert(
        config_flow._schema({}, True),
        custom_serializer=cv.custom_serializer,
    )
    assert converted


def test_options_form_schema_serialises():
    """The Configure form can be sent to the frontend."""
    converted = convert(
        config_flow._schema({}, False),
        custom_serializer=cv.custom_serializer,
    )
    assert converted


def test_options_schema_has_nickname_but_user_schema_does_not():
    """The nickname is editable in options and serialises."""
    options = config_flow._schema({"nickname": "Bubbles"}, False)
    keys = {str(k): k for k in options.schema}
    assert "nickname" in keys
    assert keys["nickname"].default() == "Bubbles"
    converted = convert(options, custom_serializer=cv.custom_serializer)
    assert converted
    assert "nickname" not in {str(k) for k in config_flow._schema({}, True).schema}


def _run_options(nickname, title="Bubbles"):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    flow = config_flow.SourdoughOptionsFlow()
    entry = SimpleNamespace(title=title, data={}, options={})
    flow.hass = MagicMock()
    flow.handler = "x"
    flow.async_create_entry = lambda data: data
    flow._config_entry = entry
    type(flow).config_entry = property(lambda self: entry)
    result = asyncio.run(
        flow.async_step_init({"nickname": nickname, "bench_interval_hours": 12})
    )
    return result, flow.hass.config_entries.async_update_entry


def test_options_nickname_updates_title_not_options():
    result, update = _run_options("  Hugo ")
    assert "nickname" not in result
    update.assert_called_once()
    assert update.call_args.kwargs["title"] == "Hugo"


def test_options_blank_nickname_keeps_title():
    result, update = _run_options("   ")
    assert "nickname" not in result
    update.assert_not_called()
