import ast

from auditor.project import ProjectIndex


def test_index_maps_modules_and_package_initializers():
    project = ProjectIndex()
    project.add("src/bot/__init__.py", ast.parse("async def start(): pass"), None)
    project.add("src/bot/tools.py", ast.parse("def send():\n    def nested(): pass"), None)
    assert list(project.by_name["bot"][0].functions) == ["start"]
    tool_module, = project.by_name["bot.tools"]
    assert tool_module.file == "src/bot/tools.py"
    assert list(tool_module.functions) == ["send"]


def test_duplicate_module_paths_remain_visible():
    project = ProjectIndex()
    for path in ("api.py", "src/api.py", "other/api.py"):
        project.add(path, ast.parse("def handle(): pass"), None)
    assert [module.file for module in project.by_name["api"]] == ["api.py", "src/api.py"]
    assert project.by_name["other.api"][0].file == "other/api.py"


def test_indexing_files_in_an_import_cycle_does_not_follow_imports():
    project = ProjectIndex()
    project.add("bot/a.py", ast.parse("from .b import b\ndef a(): pass"), None)
    project.add("bot/b.py", ast.parse("from .a import a\ndef b(): pass"), None)
    assert list(project.by_name["bot.a"][0].functions) == ["a"]
    assert list(project.by_name["bot.b"][0].functions) == ["b"]
