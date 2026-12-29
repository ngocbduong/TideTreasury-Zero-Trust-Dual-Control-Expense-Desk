@echo off
rem Downloads the two models of AGENT_MODE=local (about 4.6 GB). Needs Ollama: https://ollama.com
rem To store them on another drive, set OLLAMA_MODELS first and restart Ollama.
setlocal
set WORK=%~dp0..\.models
mkdir "%WORK%" 2>nul
ollama pull hf.co/PaddlePaddle/PaddleOCR-VL-1.8-GGUF || goto :failed
rem Only the text half of NuExtract3: without its vision part it fits a 4 GB graphics card
curl -fL --retry 5 -C - -o "%WORK%\NuExtract3-Q4_K_M.gguf" https://huggingface.co/numind/NuExtract3-GGUF/resolve/main/NuExtract3-Q4_K_M.gguf || goto :failed
(
  echo FROM ./NuExtract3-Q4_K_M.gguf
  echo TEMPLATE "{{ .Prompt }}"
) > "%WORK%\Modelfile"
ollama create nuextract3-text -f "%WORK%\Modelfile" || goto :failed
del "%WORK%\NuExtract3-Q4_K_M.gguf" "%WORK%\Modelfile"
rmdir "%WORK%"
echo Done. Start the demo with scripts\demo.cmd
exit /b 0
:failed
echo Something failed. Run this file again to continue.
exit /b 1
