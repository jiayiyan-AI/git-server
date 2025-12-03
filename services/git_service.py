import os
import shutil
import time
import base64
from typing import Optional, Tuple, Dict, List

from dulwich.repo import Repo
from dulwich.objects import Blob, Tree, Commit


class GitService:
    def __init__(self, base_path: str):
        """初始化，设置仓库存储路径"""
        self.base_path = os.path.abspath(base_path)
        os.makedirs(self.base_path, exist_ok=True)

    def _get_repo_path(self, thread_id: str) -> str:
        """获取仓库的完整路径"""
        return os.path.join(self.base_path, f"{thread_id}.git")

    def repo_exists(self, thread_id: str) -> bool:
        """检查仓库是否存在"""
        repo_path = self._get_repo_path(thread_id)
        return os.path.exists(repo_path)

    def init_repo(self, thread_id: str) -> Tuple[Repo, bool]:
        """
        初始化仓库，返回 (仓库实例, 是否新创建)
        - 创建裸仓库
        - 设置默认分支为 main
        - 创建初始提交（空提交）
        """
        repo_path = self._get_repo_path(thread_id)

        if os.path.exists(repo_path):
            return Repo(repo_path), False

        # 确保仓库目录存在
        os.makedirs(repo_path, exist_ok=True)

        # 创建裸仓库
        repo = Repo.init_bare(repo_path)

        # 创建初始空提交
        timestamp = int(time.time())
        timezone = 0  # UTC

        # 创建空树
        tree = Tree()
        repo.object_store.add_object(tree)

        # 创建初始提交
        commit = Commit()
        commit._tree = tree.id
        commit._author = b"Git Server <git-server@localhost>"
        commit._committer = b"Git Server <git-server@localhost>"
        commit._encoding = b"UTF-8"
        commit._message = b"Initial commit"
        commit._author_time = timestamp
        commit._author_timezone = timezone
        commit._commit_time = timestamp
        commit._commit_timezone = timezone

        repo.object_store.add_object(commit)

        # 设置默认分支为 main
        repo.refs[b"refs/heads/main"] = commit.id
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/main")

        return repo, True

    def get_repo(self, thread_id: str) -> Optional[Repo]:
        """获取仓库实例，不存在返回 None"""
        repo_path = self._get_repo_path(thread_id)
        if not os.path.exists(repo_path):
            return None
        return Repo(repo_path)

    def delete_repo(self, thread_id: str) -> bool:
        """删除仓库"""
        repo_path = self._get_repo_path(thread_id)
        if not os.path.exists(repo_path):
            return False
        shutil.rmtree(repo_path)
        return True

    def get_repo_info(self, thread_id: str) -> Optional[Dict]:
        """获取仓库信息（分支、HEAD 等）"""
        repo = self.get_repo(thread_id)
        if repo is None:
            return None

        # 获取所有分支
        branches = []
        for ref in repo.refs.keys():
            if ref.startswith(b"refs/heads/"):
                branch_name = ref[len(b"refs/heads/"):].decode("utf-8")
                branches.append(branch_name)

        # 获取 HEAD 指向的分支
        head = None
        try:
            head_ref = repo.refs.read_ref(b"HEAD")
            if head_ref and head_ref.startswith(b"ref: refs/heads/"):
                head = head_ref[len(b"ref: refs/heads/"):].decode("utf-8")
        except Exception:
            pass

        return {
            "branches": branches,
            "head": head,
        }

    def _resolve_ref(self, repo: Repo, ref: str) -> Optional[bytes]:
        """
        解析 ref（分支名或 commit SHA）为 commit SHA
        返回 commit SHA 的 bytes 形式，不存在返回 None
        """
        # 尝试作为分支名
        branch_ref = f"refs/heads/{ref}".encode()
        if branch_ref in repo.refs:
            return repo.refs[branch_ref]

        # 尝试作为完整 SHA
        try:
            sha_bytes = ref.encode() if len(ref) == 40 else None
            if sha_bytes and sha_bytes in repo.object_store:
                return sha_bytes
        except Exception:
            pass

        return None

    def _get_tree_entry(self, repo: Repo, tree_sha: bytes, path: str) -> Optional[Tuple[bytes, int]]:
        """
        从 tree 中获取指定路径的条目
        返回 (sha, mode) 或 None
        """
        if not path:
            return (tree_sha, 0o040000)  # 目录模式

        parts = path.strip("/").split("/")
        current_sha = tree_sha

        for i, part in enumerate(parts):
            tree = repo.object_store[current_sha]
            if not isinstance(tree, Tree):
                return None

            found = False
            for entry in tree.items():
                name, mode, sha = entry
                if name.decode() == part:
                    current_sha = sha
                    found = True
                    # 如果是最后一个部分，返回结果
                    if i == len(parts) - 1:
                        return (sha, mode)
                    break

            if not found:
                return None

        return None

    def read_file(
        self,
        thread_id: str,
        path: str,
        ref: str = "main"
    ) -> Optional[Dict]:
        """
        读取指定路径的文件内容
        """
        repo = self.get_repo(thread_id)
        if repo is None:
            return None

        commit_sha = self._resolve_ref(repo, ref)
        if commit_sha is None:
            return None

        commit = repo.object_store[commit_sha]
        if not isinstance(commit, Commit):
            return None

        entry = self._get_tree_entry(repo, commit.tree, path)
        if entry is None:
            return None

        sha, mode = entry
        # 检查是否为文件（非目录）
        if mode == 0o040000:
            return None  # 是目录，不是文件

        blob = repo.object_store[sha]
        if not isinstance(blob, Blob):
            return None

        content = blob.data
        # 尝试以 UTF-8 解码
        try:
            content_str = content.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            content_str = base64.b64encode(content).decode("ascii")
            encoding = "base64"

        return {
            "path": path,
            "ref": ref,
            "sha": sha.decode() if isinstance(sha, bytes) else sha.hex(),
            "content": content_str,
            "encoding": encoding,
            "size": len(content),
        }

    def _build_tree_with_file(
        self,
        repo: Repo,
        base_tree_sha: Optional[bytes],
        path: str,
        blob_sha: Optional[bytes],  # None 表示删除
        mode: int = 0o100644
    ) -> bytes:
        """
        构建新的 tree，包含指定路径的文件变更
        返回新 tree 的 SHA
        """
        parts = path.strip("/").split("/")

        def build_recursive(current_tree_sha: Optional[bytes], depth: int) -> bytes:
            # 获取当前层级的 tree 条目
            entries = {}
            if current_tree_sha:
                tree = repo.object_store[current_tree_sha]
                if isinstance(tree, Tree):
                    for entry in tree.items():
                        name, entry_mode, sha = entry
                        entries[name.decode()] = (entry_mode, sha)

            part = parts[depth]

            if depth == len(parts) - 1:
                # 最后一层，设置或删除文件
                if blob_sha is not None:
                    entries[part] = (mode, blob_sha)
                elif part in entries:
                    del entries[part]
            else:
                # 中间层，递归处理子 tree
                sub_tree_sha = None
                if part in entries:
                    sub_mode, sub_sha = entries[part]
                    if sub_mode == 0o040000:
                        sub_tree_sha = sub_sha

                new_sub_tree_sha = build_recursive(sub_tree_sha, depth + 1)
                entries[part] = (0o040000, new_sub_tree_sha)

            # 构建新 tree
            new_tree = Tree()
            for name, (entry_mode, sha) in sorted(entries.items()):
                new_tree.add(name.encode(), entry_mode, sha)

            repo.object_store.add_object(new_tree)
            return new_tree.id

        return build_recursive(base_tree_sha, 0)

    def write_file(
        self,
        thread_id: str,
        path: str,
        content: str,
        message: str,
        branch: str = "main",
        encoding: str = "utf-8",
        author_name: str = "Git Server",
        author_email: str = "git-server@localhost"
    ) -> Optional[Dict]:
        """
        写入文件并创建 commit
        """
        repo = self.get_repo(thread_id)
        if repo is None:
            return None

        # 检查分支是否存在
        branch_ref = f"refs/heads/{branch}".encode()
        if branch_ref not in repo.refs:
            return None

        parent_sha = repo.refs[branch_ref]
        parent_commit = repo.object_store[parent_sha]

        # 解码内容
        if encoding == "base64":
            file_content = base64.b64decode(content)
        else:
            file_content = content.encode("utf-8")

        # 创建 blob
        blob = Blob.from_string(file_content)
        repo.object_store.add_object(blob)

        # 构建新 tree
        new_tree_sha = self._build_tree_with_file(
            repo, parent_commit.tree, path, blob.id
        )

        # 创建 commit
        timestamp = int(time.time())
        author = f"{author_name} <{author_email}>".encode()

        commit = Commit()
        commit._tree = new_tree_sha
        commit._parents = [parent_sha]
        commit._author = author
        commit._committer = author
        commit._encoding = b"UTF-8"
        commit._message = message.encode("utf-8")
        commit._author_time = timestamp
        commit._author_timezone = 0
        commit._commit_time = timestamp
        commit._commit_timezone = 0

        repo.object_store.add_object(commit)

        # 更新分支引用
        repo.refs[branch_ref] = commit.id

        return {
            "path": path,
            "branch": branch,
            "commit_sha": commit.id.decode() if isinstance(commit.id, bytes) else commit.id.hex(),
            "message": message,
        }

    def delete_file(
        self,
        thread_id: str,
        path: str,
        message: str,
        branch: str = "main",
        author_name: str = "Git Server",
        author_email: str = "git-server@localhost"
    ) -> Optional[Dict]:
        """
        删除文件并创建 commit
        """
        repo = self.get_repo(thread_id)
        if repo is None:
            return None

        # 检查分支是否存在
        branch_ref = f"refs/heads/{branch}".encode()
        if branch_ref not in repo.refs:
            return None

        parent_sha = repo.refs[branch_ref]
        parent_commit = repo.object_store[parent_sha]

        # 检查文件是否存在
        entry = self._get_tree_entry(repo, parent_commit.tree, path)
        if entry is None:
            return None

        # 构建新 tree（删除文件）
        new_tree_sha = self._build_tree_with_file(
            repo, parent_commit.tree, path, None
        )

        # 创建 commit
        timestamp = int(time.time())
        author = f"{author_name} <{author_email}>".encode()

        commit = Commit()
        commit._tree = new_tree_sha
        commit._parents = [parent_sha]
        commit._author = author
        commit._committer = author
        commit._encoding = b"UTF-8"
        commit._message = message.encode("utf-8")
        commit._author_time = timestamp
        commit._author_timezone = 0
        commit._commit_time = timestamp
        commit._commit_timezone = 0

        repo.object_store.add_object(commit)

        # 更新分支引用
        repo.refs[branch_ref] = commit.id

        return {
            "path": path,
            "branch": branch,
            "commit_sha": commit.id.decode() if isinstance(commit.id, bytes) else commit.id.hex(),
            "deleted": True,
        }

    def list_directory(
        self,
        thread_id: str,
        path: str = "",
        ref: str = "main"
    ) -> Optional[Dict]:
        """
        列出目录内容
        """
        repo = self.get_repo(thread_id)
        if repo is None:
            return None

        commit_sha = self._resolve_ref(repo, ref)
        if commit_sha is None:
            return None

        commit = repo.object_store[commit_sha]
        if not isinstance(commit, Commit):
            return None

        # 获取目标 tree
        if path:
            entry = self._get_tree_entry(repo, commit.tree, path)
            if entry is None:
                return None
            tree_sha, mode = entry
            if mode != 0o040000:
                return None  # 不是目录
        else:
            tree_sha = commit.tree

        tree = repo.object_store[tree_sha]
        if not isinstance(tree, Tree):
            return None

        entries = []
        for item in tree.items():
            name, mode, sha = item
            entry_path = f"{path}/{name.decode()}".strip("/") if path else name.decode()

            entry_info = {
                "name": name.decode(),
                "path": entry_path,
                "sha": sha.decode() if isinstance(sha, bytes) else sha.hex(),
            }

            if mode == 0o040000:
                entry_info["type"] = "directory"
            else:
                entry_info["type"] = "file"
                # 获取文件大小
                blob = repo.object_store[sha]
                if isinstance(blob, Blob):
                    entry_info["size"] = len(blob.data)

            entries.append(entry_info)

        return {
            "path": path,
            "ref": ref,
            "entries": entries,
        }
