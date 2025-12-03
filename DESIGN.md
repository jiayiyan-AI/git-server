# Git Server 设计文档

## 1. 项目概述

基于 Python 和 Dulwich 实现的 Git Server，提供 HTTP 协议的 Git 仓库托管服务。每个仓库通过 `thread_id` 标识，对外暴露 RESTful API 接口，支持标准 Git 操作（clone、push、pull 等），并预留鉴权扩展点。

## 2. 技术选型

| 组件 | 技术方案 | 说明 |
|------|----------|------|
| Web 框架 | FastAPI | 异步支持、自动 API 文档、易于扩展 |
| Git 核心 | Dulwich | 纯 Python Git 实现，无需系统 Git |
| ASGI 服务器 | Uvicorn | 高性能异步服务器 |

## 3. 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                      Git Client                         │
│                (git clone/push/pull)                    │
└─────────────────────┬───────────────────────────────────┘
                      │ HTTP/HTTPS
                      ▼
┌─────────────────────────────────────────────────────────┐
│                    FastAPI Server                       │
├─────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐  │
│  │ Auth Layer  │  │  API Layer  │  │ Git Smart HTTP  │  │
│  │  (预留)     │  │ (仓库管理)   │  │   Protocol      │  │
│  └─────────────┘  └─────────────┘  └─────────────────┘  │
├─────────────────────────────────────────────────────────┤
│                   Dulwich Backend                       │
│              (Git 仓库读写操作)                          │
└─────────────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────┐
│                   File System                           │
│                 (Git 仓库存储)                           │
└─────────────────────────────────────────────────────────┘
```

## 4. 目录结构

```
git-server/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI 应用入口
│   ├── config.py            # 配置管理
│   ├── routers/
│   │   ├── __init__.py
│   │   └── git.py           # Git API 及 Smart HTTP 协议
│   ├── services/
│   │   ├── __init__.py
│   │   └── git_service.py   # Git 操作封装
│   └── middleware/
│       ├── __init__.py
│       └── auth.py          # 鉴权中间件（预留）
├── repositories/            # Git 仓库存储目录
├── tests/
│   ├── __init__.py
│   └── test_git.py
├── requirements.txt
├── DESIGN.md
└── README.md
```

## 5. API 设计

所有接口以 `thread_id` 作为路径区分，每个 `thread_id` 对应一个独立的 Git 仓库。

### 5.1 仓库管理 API

| 方法 | 路径 | 描述 |
|------|------|------|
| POST | `/{thread_id}/init` | 初始化仓库（如不存在则创建） |
| GET | `/{thread_id}/info` | 获取仓库信息 |
| DELETE | `/{thread_id}` | 删除仓库 |

#### 请求/响应示例

**初始化仓库**
```http
POST /abc123/init
```

**响应**
```json
{
  "thread_id": "abc123",
  "created": true,
  "default_branch": "main",
  "clone_url": "http://localhost:8000/abc123/repo.git"
}
```

**获取仓库信息**
```http
GET /abc123/info
```

**响应**
```json
{
  "thread_id": "abc123",
  "exists": true,
  "branches": ["main", "dev"],
  "head": "main",
  "clone_url": "http://localhost:8000/abc123/repo.git"
}
```

### 5.2 Git Smart HTTP 协议

支持 Git Smart HTTP 协议，兼容标准 Git 客户端：

| 方法 | 路径 | 描述 |
|------|------|------|
| GET | `/{thread_id}/repo.git/info/refs` | 获取引用信息 |
| POST | `/{thread_id}/repo.git/git-upload-pack` | 处理 fetch/clone |
| POST | `/{thread_id}/repo.git/git-receive-pack` | 处理 push |

### 5.3 URL 结构说明

```
http://localhost:8000/{thread_id}/repo.git
                      └────┬────┘
                       仓库标识
```

**示例：**
- 仓库克隆地址：`http://localhost:8000/abc123/repo.git`
- 仓库初始化：`POST http://localhost:8000/abc123/init`
- 仓库信息：`GET http://localhost:8000/abc123/info`

## 6. 核心模块设计

### 6.1 GitService

封装 Dulwich 操作，提供统一的 Git 仓库管理接口：

```python
class GitService:
    def __init__(self, base_path: str):
        """初始化，设置仓库存储路径"""

    def init_repo(self, thread_id: str) -> Tuple[Repository, bool]:
        """
        初始化仓库，返回 (仓库实例, 是否新创建)
        - 创建裸仓库
        - 设置默认分支为 main
        - 创建初始提交（空提交）
        """

    def get_repo(self, thread_id: str) -> Optional[Repository]:
        """获取仓库实例，不存在返回 None"""

    def delete_repo(self, thread_id: str) -> bool:
        """删除仓库"""

    def get_repo_info(self, thread_id: str) -> Optional[Dict]:
        """获取仓库信息（分支、HEAD 等）"""

    def repo_exists(self, thread_id: str) -> bool:
        """检查仓库是否存在"""
```

### 6.2 Smart HTTP Handler

处理 Git 客户端的 Smart HTTP 请求：

```python
class GitHTTPHandler:
    async def handle_info_refs(
        self, thread_id: str, service: str
    ) -> Response:
        """处理 info/refs 请求，返回引用信息"""

    async def handle_upload_pack(
        self, thread_id: str, request: Request
    ) -> Response:
        """处理 git-upload-pack（clone/fetch）"""

    async def handle_receive_pack(
        self, thread_id: str, request: Request
    ) -> Response:
        """处理 git-receive-pack（push）"""
```

### 6.3 鉴权中间件（预留）

```python
class AuthMiddleware:
    """
    预留鉴权接口，当前实现为透传。
    后续可扩展支持：
    - Basic Auth
    - Token Auth
    - OAuth2
    - 基于 thread_id 的权限控制
    """

    async def __call__(self, request: Request, call_next):
        # TODO: 实现鉴权逻辑
        # thread_id = extract_thread_id(request.url.path)
        # user = await self.authenticate(request)
        # await self.authorize(user, thread_id, action)
        return await call_next(request)
```

## 7. 配置项

```python
class Settings:
    # 服务配置
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # 仓库存储路径
    REPO_BASE_PATH: str = "./repositories"

    # 鉴权配置（预留）
    AUTH_ENABLED: bool = False
    AUTH_SECRET_KEY: str = ""
```

## 8. 使用示例

### 启动服务

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 客户端操作

```bash
# 初始化仓库
curl -X POST http://localhost:8000/abc123/init

# 克隆仓库
git clone http://localhost:8000/abc123/repo.git

# 推送代码
cd repo
echo "Hello" > README.md
git add .
git commit -m "Initial commit"
git push origin main

# 查看仓库信息
curl http://localhost:8000/abc123/info

# 删除仓库
curl -X DELETE http://localhost:8000/abc123
```

## 9. 依赖列表

```
fastapi>=0.104.0
uvicorn>=0.24.0
dulwich>=0.21.0
pydantic>=2.0.0
pydantic-settings>=2.0.0
```

## 10. 后续扩展

1. **鉴权系统**：实现 Basic Auth / Token / OAuth2
2. **权限管理**：基于 thread_id 的读写权限控制
3. **Webhook**：支持 push 事件回调
4. **仓库统计**：提交数、分支数等

## 11. 设计约定

1. **thread_id 格式**：UUID，暂不做格式校验
2. **协议支持**：仅支持 HTTP，不支持 SSH
3. **仓库初始化**：clone 时仓库必须已存在（由外部服务保障），不自动创建
4. **默认分支**：初始化时默认分支为 `main`，包含一个初始空提交
