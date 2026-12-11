from fastapi import (
    APIRouter, 
    WebSocket, 
    WebSocketDisconnect, 
    Depends
)
from typing import List
from uuid import uuid4
from datetime import datetime

from app.utils.result_response import Result
from app.utils.result_response import ResultCode
from app.services.chat_message_service import ChatMessageOperator
from app.schemas.chat_message.chat_message import ChatMessageSchema, WSChatMsg
from app.services.chat_session_service import ChatSessionOperator
from app.services.news_detail_service import NewsDetailOperator
from app.services.ai_service import ai_service
from app.core.user_deps import get_current_user, get_user_by_token
from app.models.user_model import UserModel
from app.utils.log import logger
from app.config.redis_config import redis_client


chat_message_router = APIRouter()
chat_msg = ChatMessageOperator()
chat_session = ChatSessionOperator()
news_detail = NewsDetailOperator()


@chat_message_router.get(
    "/get_by_session_id", response_model=Result[List[ChatMessageSchema]]
)
async def get_by_session_id(session_id: int, user: UserModel = Depends(get_current_user)):
    """通过session id查用户历史消息"""
    try:
        chat_message = await chat_msg.get_chat_message_by_session_id(session_id, user.id)
        result = [ChatMessageSchema.model_validate(item) for item in chat_message]
        logger.info(f"通过session_id:{session_id}查询用户历史消息成功")
        return Result.success(result)
    except Exception as e:
        logger.error(
            f"通过session_id:{session_id}查询用户历史消息失败，错误信息：{str(e)}"
        )
        return Result.error(ResultCode.SYSTEM_ERROR)


@chat_message_router.websocket("/ws/chat_with_ai")
async def ws_chat_with_ai(
    websocket: WebSocket, 
):
    await websocket.accept()
    try:
        req = WSChatMsg.model_validate(await websocket.receive_json())
        # token 不入日志
        logger.info(
            f"当前({datetime.now()}), 用户请求：{req.model_dump(exclude={'token'})}"
        )
    except WebSocketDisconnect:
        logger.warning("WS 客户端在发送有效首帧前断开")
        return
    except Exception:
        # 首帧非 JSON / pydantic 校验失败等。注意 model_validate 抛的是
        # pydantic.ValidationError，不是 error_schemas 里的同名自定义异常
        await websocket.close(code=1008, reason="invalid ChatMsg")
        logger.exception("WS 首帧解析失败")
        return

    # 鉴权：与 HTTP 侧同一套校验链（黑名单 -> 验签 -> 查用户）
    user = await get_user_by_token(req.token)
    if user is None:
        await websocket.close(code=1008, reason="unauthorized")
        logger.warning("WS 鉴权失败：token 无效或缺失")
        return
    # 身份以 token 为准，忽略客户端传入的 user_id；清空 token 避免漏进下游日志
    req.user_id = user.id
    req.token = None

    # 会话归属校验：禁止向他人会话写消息 / 读取他人上下文
    if req.session_id is not None:
        session = await chat_session.get_session_by_id(req.session_id)
        if session is None or session.user_id != user.id:
            await websocket.close(code=1008, reason="session forbidden")
            logger.warning(
                f"WS 会话归属校验失败：user_id={user.id}, session_id={req.session_id}"
            )
            return

    try:
        await ai_service.websocket_stream(websocket, req, websocket)
    except WebSocketDisconnect as e:
        logger.error(f"/ws/chat_with_ai 轮询接口出错：{str(e)}")
        raise e
    finally:
        await websocket.close()
        if req.session_id is not None:
            now_time = datetime.now()
            update_time = {"update_time": now_time}
            await chat_session.update_session(req.session_id, update_time)