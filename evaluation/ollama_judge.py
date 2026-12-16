import asyncio
import json

from deepeval.models import DeepEvalBaseLLM
from ollama import Client


class OllamaJudge(DeepEvalBaseLLM):
    def __init__(self, model="llama3.2:latest", host="http://localhost:11434"):
        self.model_name = model
        self.client = Client(host=host, timeout=120)
        super().__init__(model_name=model)

    def load_model(self):
        return self.client

    def generate(self, prompt: str, schema=None):
        response = self.client.chat(
            model=self.model_name, stream=False,
            format=schema.model_json_schema() if schema else "json",
            options={"temperature": 0, "num_predict": 2048, "num_ctx": 8192},
            messages=[{"role": "user", "content": prompt + "\nKeep all reasons concise. Return only valid JSON."}],
        )
        content = response.message.content or ""
        return schema.model_validate(json.loads(content)) if schema else content

    async def a_generate(self, prompt: str, schema=None):
        return await asyncio.to_thread(self.generate, prompt, schema)

    def get_model_name(self):
        return f"local/{self.model_name}"
