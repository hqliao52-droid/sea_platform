from pydantic import BaseModel, Field

class FileSchema(BaseModel):
    file_url: str = Field(None, description="文件URL")
    filename: str = Field(None, description="文件名")
    content_type: str = Field(None, description="文件类型")