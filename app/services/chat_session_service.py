from typing import List, Optional

from app.utils.log import logger
from app.utils.utils import generate_id
from app.models.chat_session import ChatSession
from app.schemas.chat_session.chat_session import ChatSessionSchema
from app.crud.data_crud.chat_message import ChatMessageCRUD
from app.crud.data_crud.chat_session import ChatSessionCRUD
from app.config.pg_config import AsyncSessionLocal


class ChatSessionOperator:
    """会话窗口操作类"""

    def __init__(self):
        self.chat_session_curd = ChatSessionCRUD()
        self.chat_message_curd = ChatMessageCRUD()

    async def get_chat_session_by_id(self, id: int) -> Optional[ChatSessionSchema]:
        async with AsyncSessionLocal() as db:
            try:
                chat_session = await self.chat_session_curd.get(db, id)
                chat_session_result = ChatSessionSchema.model_validate(chat_session)
                return chat_session_result
            except Exception as e:
                logger.exception(e)
                return None

    async def get_chat_session_by_llm_id(
            self, 
            llm_id: int
        ) -> Optional[List[ChatSessionSchema]]:
        async with AsyncSessionLocal() as db:
            try:
                chat_session = await self.chat_session_curd.get_chat_session_by_llm_id(
                    db, llm_id
                )
                chat_session_result = [
                    ChatSessionSchema.model_validate(item) for item in chat_session
                ]
                return chat_session_result
            except Exception as e:
                logger.exception(e)
                return None

    async def get_session_by_id(self, session_id: int) -> Optional[ChatSession]:
        async with AsyncSessionLocal() as db:
            try:
                session = await self.chat_session_curd.get(db = db, obj_id = session_id)
                return session
            except Exception as e:
                logger.exception(e)
                return None

    async def get_chat_session_by_user_id(
        self, 
        user_id: int
    ) -> Optional[List[ChatSessionSchema]]:
        async with AsyncSessionLocal() as db:
            try:
                chat_session = await self.chat_session_curd.get_chat_session_by_user_id(
                    db, user_id
                )
                chat_session_result = [
                    ChatSessionSchema.model_validate(item) for item in chat_session
                ]
                return chat_session_result
            except Exception as e:
                logger.exception(e)
                return None

    async def new_session(self, user_id: int) -> Optional[ChatSessionSchema]:
        async with AsyncSessionLocal() as db:
            try:
                thread_id = generate_id(prefix="thread")
                new_session = ChatSession(
                    user_id=user_id, 
                    llm_id=1, 
                    session_topic="新会话",
                    thread_id=thread_id,
                    is_old_api=False
                )
                chat_session_result = await self.chat_session_curd.insert(
                    db, new_session
                )
                await db.commit()
                logger.info(f"新的会话创建成功：{chat_session_result}")
                return ChatSessionSchema.model_validate(chat_session_result)
            except Exception as e:
                logger.exception(e)
                return None

    async def new_chat_session_by_user_id(self, user_id: int) -> Optional[ChatSessionSchema]:
        async with AsyncSessionLocal() as db:
            try:
                chat_session = (
                    await self.chat_session_curd.get_new_chat_session_by_user_id(
                        db, user_id
                    )
                )
                if chat_session:  # 存在会话，进一步查询该会话是否为空消息
                    has_msg = (
                        await self.chat_message_curd.get_chat_message_by_session_id(
                            db, chat_session.id, user_id
                        )
                    )
                    if not has_msg:  # 空会话，直接返回该会话信息
                        return ChatSessionSchema.model_validate(chat_session)

                new_session = ChatSession(
                    user_id=user_id, llm_id=1, session_topic="新会话"
                )
                chat_session_result = await self.chat_session_curd.insert(
                    db, new_session
                )
                logger.info(f"新的会话创建成功：{chat_session_result}")

                await db.commit()
                return ChatSessionSchema.model_validate(chat_session_result)
            except Exception as e:
                await db.rollback()
                logger.exception(e)
                return None

    async def update_session(self, session_id: int, session_data: dict):
        async with AsyncSessionLocal() as db:
            try:
                result = await self.chat_session_curd.update_by_session_id(
                    db, session_id, session_data
                )
                logger.info(f"更新会话成功：{result}")

                await db.commit()
                return result
            except Exception as e:
                await db.rollback()
                logger.exception(f"更新失败：{str(e)}")

    async def delete_sessions(self, session_ids: list[int], user_id: int) -> int:
        if not session_ids:
            return 0

        async with AsyncSessionLocal() as db:
            try:
                result = await self.chat_session_curd.delete_by_session_id(
                    db, session_ids, user_id
                )
                await db.commit()
                logger.info(
                    f"删除会话成功 user_id={user_id}, ids={session_ids}, affected={result}"
                )
                return result
            except Exception:
                await db.rollback()
                logger.exception(
                    f"删除会话失败 user_id={user_id}, ids={session_ids}"
                )
                raise