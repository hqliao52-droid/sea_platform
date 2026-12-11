from app.utils.jwt import verify_token
from app.config.redis_config import RedisConfig
from app.services.user_service import UserService
from app.utils.log import logger
from app.models.user_model import UserModel

from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

security = HTTPBearer(auto_error=False)


redis = RedisConfig()
user_service = UserService()


async def get_user_by_token(token: str | None) -> UserModel | None:
    """校验 token 并返回用户，任一环节失败返回 None（不抛 HTTPException）。

    与 get_current_user 同一套校验链：Redis 黑名单 -> JWT 验签 -> 查用户。
    供 WebSocket 等无法使用 HTTPBearer 依赖的场景使用。
    """
    if not token:
        return None
    if await redis.check_black_list_token(token):
        logger.warning("token 已在黑名单中")
        return None
    payload = verify_token(token)
    if not payload:
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    return await user_service.get_user_by_id(int(user_id))


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> UserModel:
    """
    统一认证 -> 返回User对象
    """
    if credentials is None:
        logger.error("没有authorization")
        raise HTTPException(status_code=401, detail="未登录")

    token = credentials.credentials
    logger.info("token = %s***", token[:8]) 

    if await redis.check_black_list_token(token):
        logger.error("Token已失效")
        raise HTTPException(status_code=401, detail="Token已失效")

    payload = verify_token(token)
    if not payload:
        logger.error("Token无效")
        raise HTTPException(status_code=401, detail="Token无效")

    user_id = payload.get("sub")
    if not user_id:
        logger.error("Token缺少sub")
        raise HTTPException(status_code=401, detail="Token缺少sub")

    user: UserModel = await user_service.get_user_by_id(int(user_id))
    if not user:
        logger.error("用户不存在")
        raise HTTPException(status_code=404, detail="用户不存在")
    logger.info(f"用户:{user.username} 登录,, token校验成功！！！")
    return user
