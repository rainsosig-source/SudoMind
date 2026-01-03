"""
LLM 추론 엔진 (Ollama / HuggingFace 지원)
"""
import torch
import requests
from typing import List, Dict, Optional, Generator
from threading import Thread

import sys
sys.path.append('..')
import config


class OllamaEngine:
    """Ollama API 기반 LLM 추론 엔진"""
    
    def __init__(self, model_name: str = None, base_url: str = None):
        """
        Args:
            model_name: Ollama 모델 이름 (예: "gemma3:27b")
            base_url: Ollama 서버 URL (기본: http://localhost:11434)
        """
        self.model_name = model_name or getattr(config, 'OLLAMA_MODEL', 'gemma3:27b')
        self.base_url = base_url or getattr(config, 'OLLAMA_BASE_URL', 'http://localhost:11434')
        self._loaded = False
    
    def load(self) -> None:
        """Ollama 연결 확인"""
        if self._loaded:
            return
        
        print(f"🔄 Ollama 연결 확인: {self.base_url}")
        
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if response.status_code == 200:
                models = [m['name'] for m in response.json().get('models', [])]
                print(f"✅ Ollama 연결됨! 사용 가능한 모델: {', '.join(models[:5])}")
                
                # 모델 확인
                if not any(self.model_name in m for m in models):
                    print(f"⚠️ 모델 '{self.model_name}' 미설치. 'ollama pull {self.model_name}'로 설치하세요.")
                else:
                    print(f"✅ 모델 '{self.model_name}' 준비됨!")
                
                self._loaded = True
            else:
                raise Exception(f"Ollama 응답 오류: {response.status_code}")
        except requests.exceptions.ConnectionError:
            raise Exception(f"Ollama 서버에 연결할 수 없습니다: {self.base_url}\nOllama가 실행 중인지 확인하세요.")
    
    def generate(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str = None,
        max_new_tokens: int = None,
        temperature: float = None,
        top_p: float = None,
    ) -> str:
        """
        텍스트 생성 (Ollama API)
        """
        if not self._loaded:
            self.load()
        
        # 메시지 구성
        ollama_messages = []
        if system_prompt:
            ollama_messages.append({"role": "system", "content": system_prompt})
        ollama_messages.extend(messages)
        
        # Ollama API 호출
        payload = {
            "model": self.model_name,
            "messages": ollama_messages,
            "stream": False,
            "options": {
                "num_predict": max_new_tokens or config.MAX_NEW_TOKENS,
                "temperature": temperature or config.TEMPERATURE,
                "top_p": top_p or config.TOP_P,
            }
        }
        
        try:
            response = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=300  # 5분 타임아웃
            )
            response.raise_for_status()
            
            result = response.json()
            return result.get("message", {}).get("content", "")
            
        except requests.exceptions.Timeout:
            return "❌ 요청 시간 초과 (5분)"
        except Exception as e:
            return f"❌ Ollama 오류: {str(e)}"
    
    def generate_stream(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str = None,
        max_new_tokens: int = None,
        temperature: float = None,
        top_p: float = None,
    ) -> Generator[str, None, None]:
        """스트리밍 텍스트 생성"""
        if not self._loaded:
            self.load()
        
        ollama_messages = []
        if system_prompt:
            ollama_messages.append({"role": "system", "content": system_prompt})
        ollama_messages.extend(messages)
        
        payload = {
            "model": self.model_name,
            "messages": ollama_messages,
            "stream": True,
            "options": {
                "num_predict": max_new_tokens or config.MAX_NEW_TOKENS,
                "temperature": temperature or config.TEMPERATURE,
                "top_p": top_p or config.TOP_P,
            }
        }
        
        try:
            response = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                stream=True,
                timeout=300
            )
            
            for line in response.iter_lines():
                if line:
                    import json
                    data = json.loads(line)
                    content = data.get("message", {}).get("content", "")
                    if content:
                        yield content
                        
        except Exception as e:
            yield f"❌ 스트리밍 오류: {str(e)}"


class HuggingFaceEngine:
    """HuggingFace Transformers 기반 LLM 추론 엔진"""
    
    def __init__(self, model_name: str = None):
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.model_name = model_name or config.MODEL_NAME
        self.tokenizer = None
        self.model = None
        self._loaded = False
    
    def load(self) -> None:
        """모델 로드"""
        from transformers import AutoModelForCausalLM, AutoTokenizer
        
        if self._loaded:
            return
        
        print(f"🔄 모델 로딩 중: {self.model_name}")
        
        # 토크나이저 로드
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name,
            trust_remote_code=True
        )
        
        # dtype 설정
        dtype_map = {
            "float16": torch.float16,
            "bfloat16": torch.bfloat16,
            "float32": torch.float32,
        }
        torch_dtype = dtype_map.get(config.MODEL_DTYPE, torch.bfloat16)
        
        # 모델 로드 옵션
        load_kwargs = {
            "device_map": config.DEVICE_MAP,
            "trust_remote_code": True,
        }
        
        # 4비트 양자화 설정
        if getattr(config, 'LOAD_IN_4BIT', False):
            try:
                from transformers import BitsAndBytesConfig
                
                compute_dtype = dtype_map.get(
                    getattr(config, 'BNB_4BIT_COMPUTE_DTYPE', 'bfloat16'),
                    torch.bfloat16
                )
                
                quantization_config = BitsAndBytesConfig(
                    load_in_4bit=True,
                    bnb_4bit_compute_dtype=compute_dtype,
                    bnb_4bit_quant_type=getattr(config, 'BNB_4BIT_QUANT_TYPE', 'nf4'),
                    bnb_4bit_use_double_quant=True,
                )
                load_kwargs["quantization_config"] = quantization_config
                print("✅ 4비트 양자화 활성화됨 (NF4)")
            except ImportError:
                print("⚠️ bitsandbytes 미설치, 기본 정밀도로 로드")
                load_kwargs["torch_dtype"] = torch_dtype
        else:
            load_kwargs["torch_dtype"] = torch_dtype
        
        # 모델 로드
        try:
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_name,
                **load_kwargs
            )
        except Exception as e:
            print(f"⚠️ 모델 로드 오류: {e}")
            print("📝 CPU 오프로드 모드로 재시도...")
            load_kwargs["device_map"] = "auto"
            load_kwargs["offload_folder"] = "offload"
            if "quantization_config" in load_kwargs:
                load_kwargs["quantization_config"].llm_int8_enable_fp32_cpu_offload = True
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_name,
                **load_kwargs
            )
        
        self.model.eval()
        self._loaded = True
        print(f"✅ 모델 로드 완료! (Device: {self.model.device})")
    
    def generate(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str = None,
        max_new_tokens: int = None,
        temperature: float = None,
        top_p: float = None,
    ) -> str:
        """텍스트 생성"""
        if not self._loaded:
            self.load()
        
        # 메시지 구성
        full_messages = []
        if system_prompt:
            full_messages.append({"role": "system", "content": system_prompt})
        full_messages.extend(messages)
        
        # 채팅 템플릿 적용
        text = self.tokenizer.apply_chat_template(
            full_messages,
            tokenize=False,
            add_generation_prompt=True
        )
        
        # 토크나이즈
        inputs = self.tokenizer(text, return_tensors="pt").to(self.model.device)
        
        # 생성 파라미터
        gen_kwargs = {
            "max_new_tokens": max_new_tokens or config.MAX_NEW_TOKENS,
            "temperature": temperature or config.TEMPERATURE,
            "top_p": top_p or config.TOP_P,
            "do_sample": config.DO_SAMPLE,
            "pad_token_id": self.tokenizer.eos_token_id,
        }
        
        # 생성
        with torch.no_grad():
            outputs = self.model.generate(**inputs, **gen_kwargs)
        
        # 디코딩
        response = self.tokenizer.decode(
            outputs[0][inputs.input_ids.shape[1]:],
            skip_special_tokens=True
        )
        
        return response
    
    def generate_stream(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str = None,
        max_new_tokens: int = None,
        temperature: float = None,
        top_p: float = None,
    ) -> Generator[str, None, None]:
        """스트리밍 텍스트 생성"""
        from transformers import TextIteratorStreamer
        
        if not self._loaded:
            self.load()
        
        full_messages = []
        if system_prompt:
            full_messages.append({"role": "system", "content": system_prompt})
        full_messages.extend(messages)
        
        text = self.tokenizer.apply_chat_template(
            full_messages,
            tokenize=False,
            add_generation_prompt=True
        )
        
        inputs = self.tokenizer(text, return_tensors="pt").to(self.model.device)
        
        streamer = TextIteratorStreamer(
            self.tokenizer,
            skip_prompt=True,
            skip_special_tokens=True
        )
        
        gen_kwargs = {
            "max_new_tokens": max_new_tokens or config.MAX_NEW_TOKENS,
            "temperature": temperature or config.TEMPERATURE,
            "top_p": top_p or config.TOP_P,
            "do_sample": config.DO_SAMPLE,
            "pad_token_id": self.tokenizer.eos_token_id,
            "streamer": streamer,
        }
        
        thread = Thread(target=lambda: self.model.generate(**inputs, **gen_kwargs))
        thread.start()
        
        for text in streamer:
            yield text
        
        thread.join()


# 싱글톤 인스턴스
_engine_instance = None


def get_engine():
    """LLM 엔진 싱글톤 인스턴스 반환"""
    global _engine_instance
    if _engine_instance is None:
        # config에서 백엔드 결정
        backend = getattr(config, 'LLM_BACKEND', 'ollama')  # 기본값: ollama
        
        if backend == 'ollama':
            _engine_instance = OllamaEngine()
        else:
            _engine_instance = HuggingFaceEngine()
    
    return _engine_instance
