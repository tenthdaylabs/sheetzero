"""The build outputs the app may ask for: the picture outputs are listed and reach the build command."""
from server import server
from shared import blender


def test_picture_outputs_are_accepted():
    assert {"inside", "dusk", "walkthrough", "turntable"} <= set(server.BUILD_OUTPUTS)
    assert {"stills", "glb", "blend"} <= set(server.BUILD_OUTPUTS)


def test_they_reach_the_build_command():
    found = {"cmd": ["python3"]}
    args = blender.build_command(found, "spec.json", "out", "draft", ["stills", "inside", "dusk", "walkthrough"])
    assert "stills,inside,dusk,walkthrough" in args
