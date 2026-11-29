import argparse
import base64
import mimetypes
from pathlib import Path

from langchain_core.messages import HumanMessage
from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool, tool


def create_query_image_tool(model: BaseChatModel):
    @tool
    def query_image(image_path: str | Path, query: str) -> str:
        """Ask the model to bout the provided image."""
        image_path = Path(image_path)
        mime_type, _ = mimetypes.guess_type(image_path.name)
        if mime_type is None or not mime_type.startswith("image/"):
            raise ValueError(f"Could not determine image format from: {image_path}")

        encoded_image = base64.b64encode(image_path.read_bytes()).decode("utf-8")
        message = HumanMessage(
            content=[
                {"type": "text", "text": query},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{mime_type};base64,{encoded_image}",
                    },
                },
            ]
        )

        response = model.invoke([message])
        return str(response.content)

    return [query_image]


_all_ = ["create_query_image_tool"]
