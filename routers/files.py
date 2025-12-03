from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List

from config import settings
from services.git_service import GitService


router = APIRouter()

# 复用 git.py 中的 git_service 实例
git_service = GitService(settings.REPO_BASE_PATH)


# ============ 请求模型 ============

class FileWriteRequest(BaseModel):
    content: str
    message: str
    branch: str = "main"
    encoding: str = "utf-8"
    author_name: str = "Git Server"
    author_email: str = "git-server@localhost"


class FileDeleteRequest(BaseModel):
    message: str
    branch: str = "main"
    author_name: str = "Git Server"
    author_email: str = "git-server@localhost"


# ============ 响应模型 ============

class FileReadResponse(BaseModel):
    thread_id: str
    path: str
    ref: str
    sha: str
    content: str
    encoding: str
    size: int


class FileWriteResponse(BaseModel):
    thread_id: str
    path: str
    branch: str
    commit_sha: str
    message: str


class FileDeleteResponse(BaseModel):
    thread_id: str
    path: str
    branch: str
    commit_sha: str
    deleted: bool


class DirectoryEntry(BaseModel):
    name: str
    path: str
    type: str
    sha: str
    size: Optional[int] = None


class DirectoryListResponse(BaseModel):
    thread_id: str
    path: str
    ref: str
    entries: List[DirectoryEntry]


# ============ 文件操作 API ============

@router.get("/{thread_id}/files/{path:path}", response_model=FileReadResponse)
async def read_file(
    thread_id: str,
    path: str,
    ref: str = Query("main", description="分支名或 commit SHA")
):
    """读取文件内容"""
    if not git_service.repo_exists(thread_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    result = git_service.read_file(thread_id, path, ref)
    if result is None:
        raise HTTPException(status_code=404, detail="File not found")

    return FileReadResponse(
        thread_id=thread_id,
        path=result["path"],
        ref=result["ref"],
        sha=result["sha"],
        content=result["content"],
        encoding=result["encoding"],
        size=result["size"],
    )


@router.put("/{thread_id}/files/{path:path}", response_model=FileWriteResponse)
async def write_file(
    thread_id: str,
    path: str,
    request: FileWriteRequest
):
    """写入/更新文件"""
    if not git_service.repo_exists(thread_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    result = git_service.write_file(
        thread_id=thread_id,
        path=path,
        content=request.content,
        message=request.message,
        branch=request.branch,
        encoding=request.encoding,
        author_name=request.author_name,
        author_email=request.author_email,
    )

    if result is None:
        raise HTTPException(status_code=404, detail="Branch not found")

    return FileWriteResponse(
        thread_id=thread_id,
        path=result["path"],
        branch=result["branch"],
        commit_sha=result["commit_sha"],
        message=result["message"],
    )


@router.delete("/{thread_id}/files/{path:path}", response_model=FileDeleteResponse)
async def delete_file(
    thread_id: str,
    path: str,
    request: FileDeleteRequest
):
    """删除文件"""
    if not git_service.repo_exists(thread_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    result = git_service.delete_file(
        thread_id=thread_id,
        path=path,
        message=request.message,
        branch=request.branch,
        author_name=request.author_name,
        author_email=request.author_email,
    )

    if result is None:
        raise HTTPException(status_code=404, detail="File or branch not found")

    return FileDeleteResponse(
        thread_id=thread_id,
        path=result["path"],
        branch=result["branch"],
        commit_sha=result["commit_sha"],
        deleted=result["deleted"],
    )


# ============ 目录列表 API ============

@router.get("/{thread_id}/list/{path:path}", response_model=DirectoryListResponse)
async def list_directory_with_path(
    thread_id: str,
    path: str,
    ref: str = Query("main", description="分支名或 commit SHA")
):
    """列出目录内容（带路径）"""
    return await _list_directory(thread_id, path, ref)


@router.get("/{thread_id}/list", response_model=DirectoryListResponse)
async def list_directory_root(
    thread_id: str,
    ref: str = Query("main", description="分支名或 commit SHA")
):
    """列出根目录内容"""
    return await _list_directory(thread_id, "", ref)


async def _list_directory(thread_id: str, path: str, ref: str) -> DirectoryListResponse:
    """列出目录内容的内部实现"""
    if not git_service.repo_exists(thread_id):
        raise HTTPException(status_code=404, detail="Repository not found")

    result = git_service.list_directory(thread_id, path, ref)
    if result is None:
        raise HTTPException(status_code=404, detail="Directory or ref not found")

    entries = [
        DirectoryEntry(
            name=entry["name"],
            path=entry["path"],
            type=entry["type"],
            sha=entry["sha"],
            size=entry.get("size"),
        )
        for entry in result["entries"]
    ]

    return DirectoryListResponse(
        thread_id=thread_id,
        path=result["path"],
        ref=result["ref"],
        entries=entries,
    )
