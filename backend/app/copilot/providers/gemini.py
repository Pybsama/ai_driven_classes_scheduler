"""Structured-output call to Gemini: one request, JSON schema enforced, no tools."""

from app.copilot.prompt import SYSTEM_PROMPT, user_prompt
from app.copilot.schema import CopilotContext, Draft

TIMEOUT_MS = 30_000


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    def parse(self, text: str, context: CopilotContext) -> Draft:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))
        response = client.models.generate_content(
            model=self.model,
            contents=user_prompt(text, context),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0,
                response_mime_type="application/json",
                response_json_schema=Draft.model_json_schema(),
            ),
        )
        return Draft.model_validate_json(response.text or "")
