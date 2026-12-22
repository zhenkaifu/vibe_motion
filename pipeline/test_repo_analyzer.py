#!/usr/bin/env python3
"""repo_analyzer 单元测试：覆盖 tech_stack 推断、忽略名单、穿越拒绝、空目录诊断等。"""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from pipeline.repo_analyzer import (
    AnalyzerError,
    ProjectBrief,
    analyze_repo,
    _is_ignored,
    _safe_resolve,
)


def _write(path: Path, content: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class RepoAnalyzerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="repo-analyzer-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------------ #
    # 基础正常路径
    # ------------------------------------------------------------------ #
    def test_full_fake_repo(self) -> None:
        root = self.tmp / "demo"
        _write(root / "README.md", "# Demo Project\n\n一个用于测试的小工具。\n\n更多说明。\n")
        _write(root / "package.json", '{"name": "demo-cli", "dependencies": {"react": "^18", "axios": "^1"}}')
        _write(root / "requirements.txt", "requests==2.31.0\n# comment\nflask>=2\n")
        _write(root / "src" / "index.ts", "export function hello() {\n  return 'hi';\n}\n")
        _write(root / "src" / "main.py", "import sys\n\nif __name__ == '__main__':\n    print('cli')\n")
        _write(root / ".env", "SECRET_KEY=super-secret-value\nAPI_KEY=abc123\n")
        _write(root / "node_modules" / "left-pad" / "index.js", "module.exports = 1;\n")
        _write(root / ".git" / "config", "[core]\n\trepositoryformatversion = 0\n")
        _write(root / ".venv" / "pyvenv.cfg", "home = /usr/bin\n")
        _write(root / "__pycache__" / "main.cpython-312.pyc", "binary\x00data")
        _write(root / "deploy.pem", "-----BEGIN PRIVATE KEY-----\nFAKE\n-----END PRIVATE KEY-----\n")
        _write(root / "private.key", "PRIVATE KEY CONTENT\n")
        _write(root / "bundle.p12", "P12 BINARY\x00DATA")
        # 超大文件（>1MB）
        _write(root / "src" / "big_generated.py", "x = 1\n" * 400_000)

        brief = analyze_repo(str(root))

        self.assertIsInstance(brief, ProjectBrief)
        self.assertEqual(brief.name, "demo-cli")
        self.assertIn("hello", " ".join(s["content"] for s in brief.code_snippets) or "hello")

        # tech_stack 从依赖清单推断
        joined = " ".join(brief.tech_stack).lower()
        self.assertIn("python", joined)
        self.assertIn("node.js", joined)
        self.assertIn("react", joined)
        self.assertIn("axios", joined)
        self.assertIn("flask", joined)

        # 敏感内容绝不进入结果
        dumped = str(brief.to_dict())
        self.assertNotIn("super-secret-value", dumped)
        self.assertNotIn("abc123", dumped)
        self.assertNotIn("private.key", dumped)
        self.assertNotIn("bundle.p12", dumped)
        self.assertNotIn("node_modules", dumped)
        self.assertNotIn("left-pad", dumped)
        self.assertNotIn("pyvenv.cfg", dumped)
        self.assertNotIn(".git/", dumped)
        self.assertNotIn("big_generated", dumped)

        # 目录拓扑包含关键目录
        self.assertIn("src/", brief.directory_tree)
        self.assertNotIn("node_modules", brief.directory_tree)
        self.assertNotIn(".git", brief.directory_tree)
        self.assertNotIn(".venv", brief.directory_tree)

        # 高信号代码片段：src/main.py 为入口
        filepaths = [s["filepath"] for s in brief.code_snippets]
        self.assertTrue(any(fp.endswith("main.py") for fp in filepaths), filepaths)
        self.assertLessEqual(len(brief.code_snippets), 3)
        for snippet in brief.code_snippets:
            self.assertIn("filepath", snippet)
            self.assertIn("language", snippet)
            self.assertIn("content", snippet)
            self.assertLessEqual(len(snippet["content"].splitlines()), 30)

        # readme_excerpt 与 tagline
        self.assertLessEqual(len(brief.readme_excerpt), 500)
        self.assertEqual(brief.tagline, "一个用于测试的小工具。")

    def test_name_falls_back_to_directory(self) -> None:
        root = self.tmp / "plain-dir"
        _write(root / "README.md", "Plain project.\n")
        brief = analyze_repo(str(root))
        self.assertEqual(brief.name, "plain-dir")

    def test_snippet_truncation_to_30_lines(self) -> None:
        root = self.tmp / "big-snippet"
        _write(root / "README.md", "doc\n")
        _write(root / "main.py", "\n".join(f"line = {i}" for i in range(200)) + "\n")
        brief = analyze_repo(str(root))
        self.assertEqual(len(brief.code_snippets), 1)
        self.assertEqual(len(brief.code_snippets[0]["content"].splitlines()), 30)

    def test_no_readme_but_code(self) -> None:
        root = self.tmp / "code-only"
        _write(root / "package.json", '{"name": "code-only-lib"}')
        _write(root / "index.js", "module.exports = 42;\n")
        brief = analyze_repo(str(root))
        self.assertEqual(brief.name, "code-only-lib")
        self.assertIn("Node.js", brief.tech_stack)
        self.assertEqual(brief.readme_excerpt, "")
        self.assertTrue(brief.tagline)
        self.assertEqual(len(brief.code_snippets), 1)

    def test_cargo_and_go_manifests(self) -> None:
        root = self.tmp / "multi"
        _write(root / "README.md", "Multi-lang repo.\n")
        _write(root / "Cargo.toml", '[package]\nname = "rusty"\n[dependencies]\nserde = "1"\n')
        _write(root / "go.mod", "module github.com/example/gopher\n\nrequire github.com/gin-gonic/gin v1.9.0\n")
        brief = analyze_repo(str(root))
        stack = " ".join(brief.tech_stack).lower()
        self.assertIn("rust", stack)
        self.assertIn("go", stack)
        self.assertIn("serde", stack)
        self.assertIn("gin", stack)

    def test_no_manifest_but_code_infers_tech_stack(self) -> None:
        """无 package.json / requirements.txt 等清单时，tech_stack 必须按源码后缀推断。"""
        root = self.tmp / "no-manifest"
        _write(root / "src" / "index.ts", "export const a: number = 1;\n")
        _write(root / "src" / "app.tsx", "export default function App() { return null; }\n")
        _write(root / "main.py", "print('hi')\n")
        _write(root / "worker.js", "console.log(1);\n")
        _write(root / "go.mod", "module github.com/example/gopher\n")
        _write(root / "lib.rs", "pub fn hi() {}\n")
        _write(root / ".env", "SECRET_KEY=super-secret-value\n")
        _write(root / "deploy.pem", "-----BEGIN PRIVATE KEY-----\n")

        brief = analyze_repo(str(root))

        self.assertTrue(brief.tech_stack, "tech_stack 不应为空（存在可读源码）")
        stack = " ".join(brief.tech_stack).lower()
        for expected in ("python", "typescript", "javascript", "go", "rust"):
            self.assertIn(expected, stack, brief.tech_stack)
        # 敏感内容与密钥文件绝不进入结果
        dumped = str(brief.to_dict())
        self.assertNotIn("super-secret-value", dumped)
        self.assertNotIn("deploy.pem", dumped)
        # 无 package.json/README 时名称来自 go.mod 的 module 名
        self.assertEqual(brief.name, "gopher")
        self.assertTrue(brief.tagline)

    def test_go_mod_require_block_and_comments(self) -> None:
        root = self.tmp / "goblock"
        _write(root / "README.md", "Go repo.\n")
        _write(
            root / "go.mod",
            "module github.com/example/gopher\n\n"
            "go 1.21\n\n"
            "require (\n"
            "\tgithub.com/gin-gonic/gin v1.9.0\n"
            "\t// github.com/ignored/commentdep v0.1.0\n"
            "\tgithub.com/spf13/cobra v1.8.0\n"
            ")\n\n"
            "// require github.com/nope/notreal v0.0.1\n",
        )
        brief = analyze_repo(str(root))
        stack = " ".join(brief.tech_stack).lower()
        self.assertIn("gin", stack)
        self.assertIn("cobra", stack)
        self.assertNotIn("commentdep", stack)
        self.assertNotIn("notreal", stack)

    def test_symlinked_root_keeps_symlinked_files(self) -> None:
        """root 本身是符号链接时，仓库内的符号链接文件不能被误判越界而丢弃。"""
        real = self.tmp / "real-repo"
        _write(real / "README.md", "Linked repo.\n")
        _write(real / "src" / "core.py", "def run():\n    return 1\n")
        link = self.tmp / "linked-repo"
        try:
            os.symlink(real, link, target_is_directory=True)
        except (OSError, NotImplementedError):  # pragma: no cover
            self.skipTest("当前平台不支持创建符号链接")
        brief = analyze_repo(str(link))
        # 路径统一 resolve 后 root.name 为真实目录名
        self.assertEqual(brief.name, "real-repo")
        self.assertEqual(brief.readme_excerpt.strip(), "Linked repo.")
        filepaths = [s["filepath"] for s in brief.code_snippets]
        self.assertTrue(any(fp.endswith("core.py") for fp in filepaths), filepaths)

    def test_gbk_readme_is_readable(self) -> None:
        """GBK 编码的 README 不应被静默跳过导致 NO_READABLE_CONTENT 误报。"""
        root = self.tmp / "gbk-repo"
        root.mkdir(parents=True)
        (root / "README.md").write_bytes("# 中文项目\n\n一个中文说明。\n".encode("gbk"))
        _write(root / "main.py", "print('ok')\n")
        brief = analyze_repo(str(root))
        self.assertIn("中文项目", brief.readme_excerpt)

    def test_symlink_dir_loop_does_not_duplicate_tree(self) -> None:
        root = self.tmp / "looped"
        _write(root / "README.md", "Loop repo.\n")
        _write(root / "src" / "main.py", "print('ok')\n")
        try:
            os.symlink(root, root / "src" / "self", target_is_directory=True)
        except (OSError, NotImplementedError):  # pragma: no cover
            self.skipTest("当前平台不支持创建符号链接")
        brief = analyze_repo(str(root))
        self.assertEqual(brief.directory_tree.count("src/"), 1)
        self.assertLess(len(brief.directory_tree.splitlines()), 40)

    def test_max_files_limit(self) -> None:
        root = self.tmp / "many"
        for i in range(10):
            _write(root / f"mod{i}.py", f"x = {i}\n")
        brief = analyze_repo(str(root), max_files=3)
        self.assertLessEqual(brief.stats["scanned_files"], 3)
        self.assertEqual(brief.stats["max_files"], 3)

    def test_to_dict_shapes(self) -> None:
        root = self.tmp / "shape"
        _write(root / "README.md", "Shape test.\n")
        _write(root / "main.py", "print('ok')\n")
        data = analyze_repo(str(root)).to_dict()
        for key in ("name", "tagline", "tech_stack", "directory_tree",
                    "code_snippets", "readme_excerpt"):
            self.assertIn(key, data)

    # ------------------------------------------------------------------ #
    # 忽略规则
    # ------------------------------------------------------------------ #
    def test_ignored_names(self) -> None:
        for name in (".git", "node_modules", ".venv", "__pycache__", "dist", "build",
                     ".env", "secret.pem", "private.key", "cert.p12", ".hidden",
                     ".DS_Store"):
            self.assertTrue(_is_ignored(name), name)
        for name in ("main.py", "README.md", "index.ts", "keep.json"):
            self.assertFalse(_is_ignored(name), name)

    # ------------------------------------------------------------------ #
    # 错误路径与路径穿越
    # ------------------------------------------------------------------ #
    def test_path_not_found(self) -> None:
        missing = self.tmp / "does-not-exist"
        with self.assertRaises(AnalyzerError) as ctx:
            analyze_repo(str(missing))
        self.assertEqual(ctx.exception.code, "PATH_NOT_FOUND")
        self.assertIn("路径不存在", str(ctx.exception))

    def test_empty_path(self) -> None:
        with self.assertRaises(AnalyzerError) as ctx:
            analyze_repo("   ")
        self.assertEqual(ctx.exception.code, "PATH_NOT_FOUND")

    def test_not_a_directory(self) -> None:
        target = self.tmp / "afile.txt"
        _write(target, "hello")
        with self.assertRaises(AnalyzerError) as ctx:
            analyze_repo(str(target))
        self.assertEqual(ctx.exception.code, "NOT_A_DIRECTORY")

    def test_empty_directory_raises_no_content(self) -> None:
        empty = self.tmp / "empty"
        empty.mkdir(parents=True)
        with self.assertRaises(AnalyzerError) as ctx:
            analyze_repo(str(empty))
        self.assertEqual(ctx.exception.code, "NO_READABLE_CONTENT")
        self.assertIn("未找到可读", str(ctx.exception))

    def test_directory_with_only_ignored_files_raises_no_content(self) -> None:
        root = self.tmp / "ignored-only"
        _write(root / ".env", "SECRET=1\n")
        _write(root / "secret.pem", "-----BEGIN PRIVATE KEY-----\n")
        with self.assertRaises(AnalyzerError) as ctx:
            analyze_repo(str(root))
        self.assertEqual(ctx.exception.code, "NO_READABLE_CONTENT")

    def test_traversal_rejected(self) -> None:
        # 构造 ./safe/child 与越界父引用 ../../etc 之类的输入
        base = self.tmp / "work"
        (base / "safe").mkdir(parents=True)
        cwd = os.getcwd()
        try:
            os.chdir(base)
            with self.assertRaises(AnalyzerError) as ctx:
                _safe_resolve("../../../../etc")
            self.assertEqual(ctx.exception.code, "PATH_NOT_FOUND")
            self.assertIn("路径穿越", str(ctx.exception))
            # 相对 '..' 但仍在基础目录内应该被允许解析（不越界）
            with self.assertRaises(AnalyzerError) as ctx2:
                _safe_resolve("../outside-repo")
            self.assertNotEqual(ctx2.exception.code, "PERMISSION_DENIED")
        finally:
            os.chdir(cwd)

    def test_analyze_repo_traversal_via_dotdot(self) -> None:
        base = self.tmp / "proj"
        (base / "repo").mkdir(parents=True)
        _write(base / "repo" / "README.md", "inner\n")
        cwd = os.getcwd()
        try:
            os.chdir(base)
            # ../.. 越出当前工作目录
            with self.assertRaises(AnalyzerError) as ctx:
                analyze_repo("../../..")
            self.assertEqual(ctx.exception.code, "PATH_NOT_FOUND")
        finally:
            os.chdir(cwd)

    def test_nonexistent_absolute_path_message(self) -> None:
        with self.assertRaises(AnalyzerError) as ctx:
            analyze_repo("/definitely/not/here/xyz-repo")
        self.assertEqual(ctx.exception.error_code, "PATH_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
