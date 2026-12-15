from fastapi import APIRouter, Body, Depends
from typing import List

from app.utils.result_response import Result
from app.utils.result_response import ResultCode
from app.utils.ip_util import get_real_ip
from app.services.chat_session_service import ChatSessionOperator
from app.schemas.chat_session.chat_session import ChatSessionSchema, DeleteSessions
from app.core.user_deps import get_current_user
from app.models.user_model import UserModel
from app.utils.log import logger

chat_session_router = APIRouter()

chat_session_operator = ChatSessionOperator()


@chat_session_router.get(
    "/get_sessions",
    response_model=Result[List[ChatSessionSchema]]
)
async def get_chat_sessions(user: UserModel = Depends(get_current_user)):
    try:
        sessions = await chat_session_operator.get_chat_session_by_user_id(user.id)
        return Result.success(sessions or [])
    except Exception:
        logger.exception("获取会话列表失败")
        return Result.error(ResultCode.SYSTEM_ERROR)


@chat_session_router.put("/new_session", response_model=Result[ChatSessionSchema])
async def new_session(user: UserModel = Depends(get_current_user)):
    try:
        select_session = await chat_session_operator.new_chat_session_by_user_id(
            user.id
        )
        logger.info(f"用户:{user.username} 新建会话")
        if select_session is not None:
            logger.info(f"用户ID:{user.id} 新建会话成功")
            return Result.success(select_session)
        else:
            return Result.error(ResultCode.SYSTEM_ERROR)
    except Exception as e:
        logger.error(e)
        return Result.error(ResultCode.SYSTEM_ERROR)

@chat_session_router.put("/new_session_thread", response_model=Result[ChatSessionSchema])
async def new_session_thread(user: UserModel = Depends(get_current_user)):
    try:
        session = await chat_session_operator.new_session(user.id)
        if session is None:
            return Result.error(ResultCode.SYSTEM_ERROR)

        logger.info(f"用户:{user.username} 新建会话, thread_id:{session.thread_id}")
        return Result.success(session)
    except Exception as e:
        logger.error(e)
        return Result.error(ResultCode.SYSTEM_ERROR)

@chat_session_router.delete("/delete_sessions")
async def delete_sessions(request: DeleteSessions, user: UserModel = Depends(get_current_user)):
    try:
        session_count = await chat_session_operator.delete_sessions(request.session_ids, user.id)
        return Result.success(session_count)
    except Exception as e:
        logger.error(e)
        return Result.error(ResultCode.SYSTEM_ERROR)


@chat_session_router.put("/rename_session", response_model=Result[ChatSessionSchema])
async def rename_session(
    session_id: int = Body(..., embed=True, description="会话ID"),
    session_topic: str = Body(..., embed=True, min_length=1, max_length=255, description="新的会话主题"),
    user: UserModel = Depends(get_current_user),
):
    """会话重命名：仅会话归属用户可操作，token 鉴权同其他会话接口"""
    try:
        topic = session_topic.strip()
        if not topic:
            return Result.error(ResultCode.PARAM_ERROR, "会话主题不能为空")

        # 校验会话存在且归属当前用户（update_session 本身不校验归属，必须先查）
        session = await chat_session_operator.get_session_by_id(session_id)
        if session is None or session.is_deleted == 1 or session.user_id != user.id:
            return Result.error(ResultCode.DATA_NOT_EXIST_ERROR, "会话不存在")

        updated = await chat_session_operator.update_session(
            session_id, {"session_topic": topic}
        )
        if updated is None:
            return Result.error(ResultCode.SYSTEM_ERROR)

        logger.info(f"用户:{user.username} 重命名会话 session_id={session_id}")
        return Result.success(ChatSessionSchema.model_validate(updated))
    except Exception as e:
        logger.error(e)
        return Result.error(ResultCode.SYSTEM_ERROR)

