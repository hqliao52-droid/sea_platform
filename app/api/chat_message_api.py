from fastapi import (
    APIRouter, 
    WebSocket, 
    WebSocketDisconnect, 
)
from typing import List
from uuid import uuid4
from datetime import datetime

from app.utils.result_response import Result
from app.utils.result_response import ResultCode
from app.services.chat_message_service import ChatMessageOperator
from app.schemas.chat_message.chat_message import ChatMessageSchema, ChatMsg
from app.schemas.error.error_schemas import ValidationError
from app.services.chat_session_service import ChatSessionOperator
from app.services.news_detail_service import NewsDetailOperator
from app.services.ai_service import ai_service
from app.utils.log import logger
from app.config.redis_config import redis_client


chat_message_router = APIRouter()
chat_msg = ChatMessageOperator()
chat_session = ChatSessionOperator()
news_detail = NewsDetailOperator()


@chat_message_router.get(
    "/get_by_session_id", response_model=Result[List[ChatMessageSchema]]
)
async def get_by_session_id(session_id: int):
    """通过session id查用户历史消息"""
    try:
        chat_message = await chat_msg.get_chat_message_by_session_id(session_id)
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
        req = ChatMsg.model_validate(await websocket.receive_json())
        logger.info(f"当前({datetime.now()}), 用户请求：{req}")
    except (WebSocketDisconnect, ValidationError):
        await websocket.close(code=1008, reason="invalid ChatMsg")
        logger.error(f"当前({datetime.now()}), 用户请求失败：{req}")
        return

    try:
        await ai_service.websocket_stream(websocket, req, websocket)
    except WebSocketDisconnect as e:
        logger.error(f"/ws/chat_with_ai 轮询接口出错：{str(e)}")
        raise e
    finally:
        await websocket.close()
        now_time = datetime.now()
        update_time = {"update_time": now_time}
        await chat_session.update_session(req.session_id, update_time)