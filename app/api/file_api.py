import time
import os
import mimetypes

from fastapi import APIRouter, UploadFile, File, Depends

from app.services.file_service import FileService
from app.models.user_model import UserModel
from app.utils.result_response import Result, ResultCode
from app.utils.file_utils import (
    ALLOWED_IMAGE_MIME,
    MAX_AVATAR_SIZE,
    AVATAR_SIZE_ERROR,
    FileTooLargeError,
    FileUtils,
    sniff_image_mime,
)
from app.utils.log import logger
from app.core.user_deps import get_current_user

router = APIRouter()


@router.post("/upload_file", response_model=Result)
async def upload_file(
    file: UploadFile = File(...),
    user_info: UserModel = Depends(get_current_user),
):
    # filename 用 {!r} 输出，避免文件名里的换行符伪造日志行
    logger.info(
        "上传开始 | user={} | filename={!r} | content_type={}",
        user_info.username,
        file.filename,
        file.content_type,
    )

    # 安装包由部署侧放置（下载接口走 settings.APK_PATH），不允许用户上传；
    # 也避免 get_file_type 判成 "apps" 后 get_save_dir 无此键而 KeyError。
    if FileUtils.get_file_type(file.filename or "") == "apps":
        logger.warning(
            "上传拒绝(安装包) | user={} | filename={!r}",
            user_info.username, file.filename,
        )
        return Result.error(ResultCode.PARAM_ERROR, "不支持上传安装包文件")

    # content_type 以内容为准：图片用魔数嗅探，其余按扩展名推断，
    # 不再原样回传客户端声明值。读 12 字节后复位，保证后续保存读到完整内容。
    head = await file.read(12)
    await file.seek(0)
    sniffed = sniff_image_mime(head)
    content_type = (
        sniffed
        or mimetypes.guess_type(file.filename or "")[0]
        or file.content_type
        or "application/octet-stream"
    )

    start = time.perf_counter()
    result = await FileService().upload_file(file)
    cost_ms = (time.perf_counter() - start) * 1000

    # FileService 内部会把异常吞成 {"url": None, "message": ...}；
    # 失败必须返回错误码，且不外泄内部异常文本，细节只留在服务端日志。
    if not result.get("url"):
        logger.warning(
            "上传失败 | user={} | filename={!r} | 耗时 {:.1f}ms | reason={}",
            user_info.username,
            file.filename,
            cost_ms,
            result.get("message"),
        )
        return Result.error(ResultCode.SYSTEM_ERROR, "文件上传失败，请稍后重试")

    logger.info(
        "上传完成 | user={} | filename={!r} | 耗时 {:.1f}ms | url={}",
        user_info.username,
        file.filename,
        cost_ms,
        result.get("url"),
    )
    return Result.success({**result, "content_type": content_type})

# 注册时的头像上传，新用户没有token
@router.post("/register/upload_file", response_model=Result)
async def register_upload_file(file: UploadFile = File(...)):
    logger.info(
        "上传开始 | filename={!r} | content_type={}",
        file.filename,
        file.content_type,
    )

    # 1) MIME 白名单（客户端声明，不可信但能挡掉大部分随手乱传）
    if file.content_type not in ALLOWED_IMAGE_MIME:
        logger.warning(
            "上传拒绝(非法类型) | filename={!r} | content_type={}",
            file.filename, file.content_type,
        )
        return Result.error(ResultCode.PARAM_ERROR, "仅支持 jpg / jpeg / png / gif / webp 图片")

    # 2) 扩展名白名单，且必须与 MIME 匹配
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_IMAGE_MIME[file.content_type]:
        logger.warning(
            "上传拒绝(扩展名不符) | filename={!r} | content_type={}",
            file.filename, file.content_type,
        )
        return Result.error(ResultCode.FILE_ANALYSIS_ERROR, "文件扩展名与类型不匹配")

    # 3) 已知大小时提前拒绝，写入时再按实际字节数检查。
    if file.size is not None and file.size > MAX_AVATAR_SIZE:
        logger.warning(
            "上传拒绝(过大) | filename={!r} | size={}",
            file.filename, file.size,
        )
        return Result.error(ResultCode.FILE_ANALYSIS_ERROR, AVATAR_SIZE_ERROR)

    # 4) 魔数校验：防 content_type / 扩展名伪造
    head = await file.read(12)
    await file.seek(0)  # 恢复流位置，后面的 upload_file 才能读到完整内容
    sniffed = sniff_image_mime(head)
    if sniffed is None:
        logger.warning(
            "上传拒绝(魔数不符) | filename={!r} | content_type={}",
            file.filename, file.content_type,
        )
        return Result.error(ResultCode.FILE_ANALYSIS_ERROR, "文件内容不是有效图片")

    if sniffed != file.content_type:
        logger.warning(
            "上传拒绝(格式不符) | filename={!r} | content_type={} | detected={}",
            file.filename, file.content_type, sniffed,
        )
        return Result.error(ResultCode.FILE_ANALYSIS_ERROR, "图片实际格式与声明类型不一致")

    start = time.perf_counter()
    try:
        result = await FileService.upload_file(file, max_size=MAX_AVATAR_SIZE)
    except FileTooLargeError:
        logger.warning("上传拒绝(写入超限) | filename={!r}", file.filename)
        return Result.error(ResultCode.FILE_ANALYSIS_ERROR, AVATAR_SIZE_ERROR)
    cost_ms = (time.perf_counter() - start) * 1000

    if not result.get("url"):
        logger.warning(
            "上传失败 | filename={!r} | 耗时 {:.1f}ms | reason={}",
            file.filename, cost_ms, result.get("message"),
        )
        return Result.error(ResultCode.SYSTEM_ERROR, "头像上传失败，请稍后重试")

    logger.info(
        "上传完成 | filename={!r} | 耗时 {:.1f}ms | url={}",
        file.filename, cost_ms, result.get("url"),
    )
    return Result.success({**result, "content_type": sniffed})


@router.get("/download/app/latest", response_model=Result)
async def get_app_download_url():
    """
    返回最新 APK 下载地址（JSON）
    """
    android_file = None
    android_qrcode = None
    try:
        android_file = FileService.get_android_download_url()
        android_qrcode = await FileService.android_generate_qrcode()
    except Exception as e:
        return Result.error(
            ResultCode.FILE_NOT_FOUND, msg=f"Android安装包未找到{str(e)}"
        )

    ios_file = None
    ios_qrcode = None
    try:
        ios_file = FileService.get_ios_download_url()
        ios_qrcode = await FileService.ios_generate_qrcode()
    except Exception as e:
        return Result.error(ResultCode.FILE_NOT_FOUND, msg=f"IOS安装包未找到{str(e)}")
    android_url = {
        "platform": "android",
        "version": "latest",
        "url": android_file,
        "qrcode": android_qrcode,
    }
    ios_url = {
        "platform": "ios", 
        "version": "latest", 
        "url": ios_file, 
        "qrcode": ios_qrcode
    }
    result = {"android": android_url, "ios": ios_url}
    return Result.success(result)


# @router.get("/download/android")
# async def download_android():
#     """
#     Android 下载接口（直接跳转到 APK 文件）

#     用户访问：
#         /file/download/android

#     浏览器会自动跳转到：
#         /attach/apps/sea_platform_latest.apk
#     """
#     url = FileService.get_android_download_url()
#     return RedirectResponse(url=url)
