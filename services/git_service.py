import os
import shutil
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
        import time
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
