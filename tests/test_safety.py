from typer.testing import CliRunner

from applypilot.cli import app
from applypilot.config import REMOVED_CAPABILITIES


def test_cli_has_no_apply_command():
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "apply " not in result.output.lower()
    assert "easy apply" not in result.output.lower()
    assert "captcha" not in result.output.lower()


def test_removed_capabilities_are_explicit():
    assert "CAPTCHA solving" in REMOVED_CAPABILITIES
    assert "automatic job application submission" in REMOVED_CAPABILITIES
