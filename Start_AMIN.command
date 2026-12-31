#!/bin/zsh
set -eu
cd "${0:A:h}"
umask 077
export PYTHONDONTWRITEBYTECODE=1
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
export LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
unset GEMINI_API_KEY GOOGLE_API_KEY
url="http://127.0.0.1:8000"
python_bin=".venv/bin/python"
if [[ ! -x "$python_bin" ]]; then
    python_bin="../../work/venv/bin/python"
    if [[ ! -x "$python_bin" ]]; then
        echo "بيئة أمين غير موجودة. راجع ملف LOCAL_AR.md لإعادة تجهيزها."
        exit 1
    fi
fi
ready() {
    /usr/bin/curl --noproxy '*' --max-time 2 -fsS "$url/health" 2>/dev/null | /usr/bin/grep -q '"mode":"private_demo","provider_enabled":false' &&
    /usr/bin/curl --noproxy '*' --max-time 2 -fsS "$url/" 2>/dev/null | /usr/bin/grep -q '/site/mark.svg'
}
if ready; then
    echo "أمين يعمل بالفعل على $url"
    /usr/bin/open "$url"
    exit 0
fi
echo "جارٍ تشغيل أمين محليًا. اترك هذه النافذة مفتوحة أثناء الاستخدام."
echo "$url"
echo "للإيقاف اضغط Control + C"
(
    for i in {1..90}; do
        if ready; then
            /usr/bin/open "$url"
            exit 0
        fi
        /bin/sleep 1
    done
) &
exec "$python_bin" -m uvicorn local_app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
