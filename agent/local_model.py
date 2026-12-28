"""Optional CPU inference. Imported only when MODEL_MODE=local."""
import json
import os
from functools import lru_cache

from langchain_core.language_models.llms import LLM
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import PromptTemplate
from llama_cpp import Llama, LlamaGrammar


@lru_cache(maxsize=1)
def engine():
    return Llama(model_path=os.environ["MODEL_PATH"], n_ctx=2048, n_threads=4,
                 verbose=False, seed=42)


class LocalJSON(LLM):
    grammar_json: str

    @property
    def _llm_type(self):
        return "local-gguf-json"

    def _call(self, prompt, stop=None, run_manager=None, **kwargs):
        grammar = LlamaGrammar.from_json_schema(self.grammar_json, verbose=False)
        reply = engine().create_chat_completion(
            messages=[{"role": "user", "content": prompt}], grammar=grammar,
            temperature=0, max_tokens=180, stop=stop)
        return reply["choices"][0]["message"]["content"]


def generate(schema, instruction, text):
    prompt = PromptTemplate.from_template("{task}\nInput: {text}\nReturn JSON only, using this schema: {schema}")
    grammar_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    chain = prompt | LocalJSON(grammar_json=grammar_json) | PydanticOutputParser(pydantic_object=schema)
    return chain.invoke({"task": instruction, "text": text, "schema": grammar_json})
