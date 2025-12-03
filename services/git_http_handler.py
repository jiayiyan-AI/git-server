import io
import os
from typing import Optional

from dulwich.repo import Repo
from dulwich.server import DictBackend
from dulwich.web import HTTPGitApplication, HTTPGitRequest


class GitHTTPHandler:
    """处理 Git Smart HTTP 协议请求"""

    def __init__(self, git_service):
        self.git_service = git_service

    def _format_sha(self, sha: bytes) -> bytes:
        """将 SHA 格式化为 40 字符的十六进制字符串"""
        if len(sha) == 20:
            return sha.hex().encode()
        elif len(sha) == 40:
            return sha
        else:
            return sha

    def _pkt_line(self, data: bytes) -> bytes:
        """生成 pkt-line 格式数据"""
        return f"{len(data) + 4:04x}".encode() + data

    def get_info_refs(self, thread_id: str, service: str) -> Optional[bytes]:
        """
        处理 info/refs 请求，返回引用信息
        service: git-upload-pack 或 git-receive-pack
        """
        repo = self.git_service.get_repo(thread_id)
        if repo is None:
            return None

        output = io.BytesIO()

        # 写入服务公告
        service_line = f"# service={service}\n".encode()
        output.write(self._pkt_line(service_line))
        output.write(b"0000")  # flush-pkt

        # 获取引用
        refs = repo.get_refs()
        if not refs:
            output.write(b"0000")
            return output.getvalue()

        # 写入引用
        first = True

        if service == "git-upload-pack":
            capabilities = b"multi_ack multi_ack_detailed thin-pack side-band side-band-64k ofs-delta shallow no-progress include-tag no-done symref=HEAD:refs/heads/main agent=git-server/1.0"
        else:
            # receive-pack: 不使用 side-band 避免协议问题
            capabilities = b"report-status delete-refs ofs-delta agent=git-server/1.0"

        # 先写 HEAD
        if b"HEAD" in refs:
            head_sha = refs[b"HEAD"]
            sha_hex = self._format_sha(head_sha)
            line = sha_hex + b" HEAD"
            if first:
                line += b"\x00" + capabilities
                first = False
            line += b"\n"
            output.write(self._pkt_line(line))

        # 写入其他引用
        for ref, sha in sorted(refs.items()):
            if ref == b"HEAD":
                continue
            sha_hex = self._format_sha(sha)
            line = sha_hex + b" " + ref
            if first:
                line += b"\x00" + capabilities
                first = False
            line += b"\n"
            output.write(self._pkt_line(line))

        output.write(b"0000")  # flush-pkt
        return output.getvalue()

    async def handle_upload_pack(self, thread_id: str, request_body: bytes) -> Optional[bytes]:
        """处理 git-upload-pack（clone/fetch）"""
        repo = self.git_service.get_repo(thread_id)
        if repo is None:
            return None

        from dulwich.server import UploadPackHandler
        from dulwich.protocol import ReceivableProtocol

        input_stream = io.BytesIO(request_body)
        output_stream = io.BytesIO()

        def read_fn(size=-1):
            return input_stream.read(size)

        def write_fn(data):
            output_stream.write(data)

        backend = DictBackend({b"/": repo})
        proto = ReceivableProtocol(read_fn, write_fn)

        handler = UploadPackHandler(
            backend,
            [b"/"],
            proto,
            stateless_rpc=True,
            advertise_refs=False,
        )

        try:
            handler.handle()
        except Exception:
            pass

        return output_stream.getvalue()

    async def handle_receive_pack(self, thread_id: str, request_body: bytes) -> Optional[bytes]:
        """处理 git-receive-pack（push）"""
        repo = self.git_service.get_repo(thread_id)
        if repo is None:
            return None

        from dulwich.server import ReceivePackHandler
        from dulwich.protocol import ReceivableProtocol

        input_stream = io.BytesIO(request_body)
        output_stream = io.BytesIO()

        def read_fn(size=-1):
            return input_stream.read(size)

        def write_fn(data):
            output_stream.write(data)

        backend = DictBackend({b"/": repo})
        proto = ReceivableProtocol(read_fn, write_fn)

        handler = ReceivePackHandler(
            backend,
            [b"/"],
            proto,
            stateless_rpc=True,
            advertise_refs=False,
        )

        try:
            handler.handle()
        except Exception:
            pass

        return output_stream.getvalue()
