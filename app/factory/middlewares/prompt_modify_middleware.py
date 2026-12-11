from collections.abc import Awaitable, Callable
from typing import Any

from langchain.agents.middleware import (
    AgentMiddleware,
    ModelRequest,
    ModelResponse,
)
from langchain.agents.middleware.types import (
    ModelCallResult,
    StateT,
)
from langchain.messages import (
    SystemMessage,
)
from langgraph.runtime import Runtime
from langgraph.typing import ContextT


def replace_prompt_params(prompt: str) -> str:
    prompt_params = {}
    if prompt_params:
        # logger.info(f"原始提示词: {prompt}")
        # 动态填充提示词参数 将prompt里面的{{key}} 替换成{key:value}的value
        for key, val in prompt_params.items():
            prompt = prompt.replace("{{" + key + "}}", str(val))
        # logger.info(f"动态填充提示词参数: {prompt_params} -> {prompt}")
    prompt = prompt.replace("\r\n", "\n")  # 替换\r\n为\n(某些情况下效果好点)
    return prompt


class PromptMiddleware(AgentMiddleware):
    """
    根据配置动态修改系统提示词和用户消息
    """

    def __init__(self, query_replace_dict: dict | None = None) -> None:
        self.query_replace_dict: dict = query_replace_dict or {}  # 查询替换字典

    def replace_message_content(self, message_content: str) -> str:
        """
        # 替换配置中的查询替换字典  比如用户输入"台湾" 替换为"中国台湾"
        """
        for key, value in self.query_replace_dict.items():
            message_content = message_content.replace(key, value)
        return message_content

    async def abefore_model(self, state: StateT, runtime: Runtime[ContextT]) -> dict[str, Any] | None:
        # 用户消息 str | list[str|dict] 多种格式 需要处理
        user_message_content = state["messages"][-1].content
        if isinstance(user_message_content, list):
            new_user_message_content = []
            for item in user_message_content:
                if isinstance(item, dict) and "text" in item:
                    new_item = item.copy()
                    new_item["text"] = self.replace_message_content(new_item.get("text", ""))
                    new_user_message_content.append(new_item)
                elif isinstance(item, str):
                    new_user_message_content.append(self.replace_message_content(item))
                else:
                    new_user_message_content.append(item)
            user_message_content = new_user_message_content
        else:
            user_message_content = self.replace_message_content(user_message_content)
        state["messages"][-1].content = user_message_content

        return None

    async def awrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], Awaitable[ModelResponse]],
    ) -> ModelCallResult:
        system_prompt = request.system_message.content  # str | list[str|dict] 系统提示词 多种格式 需要处理

        if isinstance(system_prompt, list):
            # ["you are a helpful assistant", "you are a helpful assistant"]
            # [{"type": "text", "text": "you are a helpful assistant"}, {"type": "text", "text": "you are a helpful assistant"}]
            new_prompt = []
            for item in system_prompt:
                if isinstance(item, dict):
                    new_item = item.copy()
                    new_item["text"] = replace_prompt_params(new_item.get("text", ""))
                    new_prompt.append(new_item)
                elif isinstance(item, str):
                    new_prompt.append(replace_prompt_params(item))
                else:
                    new_prompt.append(item)
            system_prompt = new_prompt
        else:
            system_prompt = replace_prompt_params(system_prompt)

        # logger.info(f"Final System prompt: {system_prompt}")
        print(f"Final System prompt: {system_prompt}")
        request.system_message = SystemMessage(content=system_prompt)

        return await handler(request)
