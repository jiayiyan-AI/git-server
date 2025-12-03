from fastapi import APIRouter, Request, Response, HTTPException
from pydantic import BaseModel
from typing import Optional, List

from config import settings
from services.git_service import GitService
from services.git_http_handler import GitHTTPHandler


router = APIRouter()

# 初始化服务
git_service = GitService(settings.REPO_BASE_PATH)
git_http_handler = GitHTTPHandler(git_service)


# ============ 响应模型 ============

class InitResponse(BaseModel):
    thread_id: str
    created: bool
    default_branch: str
    clone_url: str


class RepoInfoResponse(BaseModel):
    thread_id: str
    exists: bool
    branches: List[str]
    head: Optional[str]
    clone_url: str


class DeleteResponse(BaseModel):
    thread_id: str
    deleted: bool


# ============ 仓库管理 API ============

@router.post("/{thread_id}/init", response_model=InitResponse)
async def init_repo(thread_id: str, request: Request):
    """初始化仓库"""
    repo, created = git_service.init_repo(thread_id)

    base_url = str(request.base_url).rstrip("/")
    clone_url = f"{base_url}/{thread_id}/repo.git"

    return InitResponse(
        thread_id=thread_id,
        created=created,
        default_branch="main",
        clone_url=clone_url,
    )


@router.get("/{thread_id}/info", response_model=RepoInfoResponse)
async def get_repo_info(thread_id: str, request: Request):
    """获取仓库信息"""
    info = git_service.get_repo_info(thread_id)

    base_url = str(request.base_url).rstrip("/")
    clone_url = f"{base_url}/{thread_id}/repo.git"

    if info is None:
        return RepoInfoResponse(
            thread_id=thread_id,
            exists=False,
            branches=[],
            head=None,
            clone_url=clone_url,
        )

    return RepoInfoResponse(
        thread_id=thread_id,
        exists=True,
        branches=info["branches"],
        head=info["head"],
        clone_url=clone_url,
    )


@router.delete("/{thread_id}", response_model=DeleteResponse)
async def delete_repo(thread_id: str):
    """删除仓库"""
    deleted = git_service.delete_repo(thread_id)
    return DeleteResponse(
        thread_id=thread_id,
        deleted=deleted,
    )


# ============ Git Smart HTTP 协议 ============

@router.get("/{thread_id}/repo.git/info/refs")
async def info_refs(thread_id: str, service: str):
    """处理 info/refs 请求"""
    if service not in ("git-upload-pack", "git-receive-pack"):
        raise HTTPException(status_code=400, detail="Invalid service")

    result = git_http_handler.get_info_refs(thread_id, service)
    if result is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    content_type = f"application/x-{service}-advertisement"
    return Response(
        content=result,
        media_type=content_type,
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/{thread_id}/repo.git/git-upload-pack")
async def upload_pack(thread_id: str, request: Request):
    """处理 git-upload-pack（clone/fetch）"""
    body = await request.body()
    result = await git_http_handler.handle_upload_pack(thread_id, body)

    if result is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    return Response(
        content=result,
        media_type="application/x-git-upload-pack-result",
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/{thread_id}/repo.git/git-receive-pack")
async def receive_pack(thread_id: str, request: Request):
    """处理 git-receive-pack（push）"""
    body = await request.body()
    result = await git_http_handler.handle_receive_pack(thread_id, body)

    if result is None:
        raise HTTPException(status_code=404, detail="Repository not found")

    return Response(
        content=result,
        media_type="application/x-git-receive-pack-result",
        headers={"Cache-Control": "no-cache"},
    )
