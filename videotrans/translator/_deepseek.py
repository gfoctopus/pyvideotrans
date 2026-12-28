# -*- coding: utf-8 -*-
from dataclasses import dataclass
from videotrans.configure.config import params
from videotrans.configure.constants import DEEPSEEK_TRANSLATION_MODEL
from videotrans.configure.excepts import StopTask
from videotrans.translator._openaicompat import OpenAICampat

@dataclass(repr=False)
class DeepSeek(OpenAICampat):

    def __post_init__(self):
        self.ainame="deepseek"
        self.model_name = DEEPSEEK_TRANSLATION_MODEL
        self.api_url = 'https://api.deepseek.com/v1/'
        self.api_key = params.get('deepseek_key', '')
        self.max_tokens=int(params.get('deepseek_max_token', 65536))

        effort=params.get('deepseek_reasoning_effort')
        if effort!='default':
            self.reasoning_effort=effort
            self.extra_body={"thinking": {"type": "enabled" if effort !='none' else "disabled"}}
        super().__post_init__()

    def _create_completion(self, kwargs):
        if not self.api_key:
            raise StopTask("Configure the DeepSeek API key before translating.")
        return super()._create_completion(kwargs)
