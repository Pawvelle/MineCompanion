"""Direct local SDK and existing recipe compiler tests, without a model backend."""

import pytest

from companion.architect.design import compile_recipe
from companion.architect.sdk import SDK_NOTES, compile_drawing, compile_program


def test_functions_assembly_curves_arrays_and_replay():
    source = """
def bay(x, width=9):
    group("row", (x,0,0), [width,11,4], repeat=3, offset=[width,0,0])
    box("base",[0,0,0],[width,1,4],"stone", parent="row")
    ogive("portal",[0,1,1],[width,10,2],"smooth_quartz",thickness=2,parent="row")
    bezier("frieze",[0,1,0],[width,8,1],"gold_block",
           points=[[0,0,0],[width//2,7,0],[width-1,0,0]],parent="row")
bay(0)
"""
    drawing = compile_program("三联拱", source)
    assert drawing.assembly.components["portal"]["copies"] == 3
    assert drawing.blueprint.size[0] == 27
    assert drawing.blueprint.version == compile_recipe("三联拱", drawing.recipe).version
    assert drawing.steps > 0
    assert drawing.program == source


def test_programmatic_detail_layer_math_and_scopes():
    source = """
def radial(i, n=20):
    angle = tau*i/n
    return [8+round(cos(angle)*7),8+round(sin(angle)*7)]
box("floor",[0,0,0],[17,1,17],"stone")
palette = ["stone_bricks", "gold_block"]
for i in range(20):
    x,z = radial(i)
    if i%2 == 1 and 0 < i < 20:
        h = 4
    else:
        h = 2
    h += 1
    for y in range(1,h):
        put("columns",x,y,z,palette[1 if y==h-1 else 0])
for x,z in [(0,0),(16,16)]:
    put("corner"+str(x),x,0,z,"glowstone")
"""
    drawing = compile_program("环廊", source)
    assert drawing.recipe == {}
    assert drawing.blueprint.materials["glowstone"] == 2
    assert drawing.blueprint.materials["gold_block"] == 20
    assert drawing.assembly.components["columns"]["first"] == ((1, 1, 1), (15, 4, 15))
    assert drawing.blueprint.version == compile_program("环廊", source).blueprint.version


def test_published_example_and_surface_voxelization():
    drawing = compile_program("示例", SDK_NOTES["example"])
    assert drawing.blueprint.size == (13, 8, 9)
    sheet = compile_program(
        "双曲面",
        "part('panel','surface',[0,0,0],[8,4,8],'bricks',points=[[0,0,0],[7,3,0],[7,0,7],[0,3,7]])",
    )
    assert sheet.blueprint.size == (8, 4, 8)
    assert compile_drawing("双曲面", sheet.recipe).blueprint.version == sheet.blueprint.version


@pytest.mark.parametrize(
    "source",
    [
        "put('a',0,0,0,'air')",
        "put('a',0,0,0,'command_block')",
        "put('a',0,0,0,'stone[facing=north]')",
        "put('a',512,0,0,'stone')",
        "put('a',0,0,-1,'stone')",
        "put('a',True,0,0,'stone')",
        "put('a',511,511,511,'stone')",
        "put('../a',0,0,0,'stone')",
        "box('a',[0,0,0],[1,2,3],'stone', script='x')",
        "box('a',[0,0,0],[128,128,128],'stone')",
        "box('a',[0,0,0],[1,1,1],'stone')\nput('a',0,2,0,'stone')",
        "for i in range(257):\n    box('a'+str(i),[0,0,0],[1,1,1],'stone')",
        "for i in range(257):\n    put('a'+str(i),0,0,0,'stone')",
        "x=1",
    ],
)
def test_sdk_rejects_budget_overrun_unknown_state_and_id_conflicts(source):
    with pytest.raises(ValueError):
        compile_program("样例", source)


def test_documented_arcade_revisions_are_replayable():
    from pathlib import Path

    path = Path(__file__).parents[1] / "docs" / "architect" / "BUILDING_SDK.md"
    blocks = path.read_text(encoding="utf-8").split("```python\n")[1:]
    program, upper = (part.partition("\n```")[0] for part in blocks)
    first = compile_program("多开间柱廊", program).blueprint
    assert first.size == (55, 29, 17) and len(first.blocks) == 7150
    program = program.replace("28 - abs(z-8)", "35 - abs(z-8)")
    final = compile_program("多开间柱廊", program.replace("for x in range(55):", upper))
    assert final.blueprint.size == (55, 36, 17) and len(final.blueprint.blocks) == 8922
    assert (
        final.blueprint.version
        == "12d86af18f4288f1c1ea7655556932ca9cf796220a0f8036947507dc35f8d039"
    )
