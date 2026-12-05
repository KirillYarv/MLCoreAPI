from typing import Any, Annotated

from pydantic import Field, BaseModel


class BaseResponse(BaseModel):
    status: Annotated[str, Field()]
    message: Annotated[str, Field(default='OK')]
    data: Annotated[Any, Field()]
