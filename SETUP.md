# أمين | AMIN

يحلّل أمين ملفات CSV محليًا ويجهّز نصوصًا مجرّدة للمهام التي تتطلب كتابة كود أو استشارة. يراجع المستخدم المهمة وأدوار الأعمدة قبل التنفيذ، ويمكنه نسخ النص بنفسه. لا يرسل الموقع الملف أو الطلب إلى Gemini أو ChatGPT. يستخدم المشروع Gemini في التقييم المنفصل على بيانات تجريبية فقط.

يدعم النموذج تسع مهام محددة. يستخدم أمين Qwen2.5-1.5B-Instruct مع أوزان DPO، ويدير LangGraph مراحل مراجعة الخطة والتحقق من الخصوصية. تعمل الواجهة العربية وخادم FastAPI على الجهاز نفسه.

## التشغيل على Apple Silicon

نفّذ الأوامر من جذر المستودع باستخدام Python 3.13. يحتاج الإعداد الأول إلى الإنترنت لتنزيل المكتبات والنموذج الأساسي مرة واحدة. يحتوي المستودع على أوزان التخصيص والمفردات.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-mac.txt
.venv/bin/python -c 'from huggingface_hub import snapshot_download; snapshot_download("mlx-community/Qwen2.5-1.5B-Instruct-4bit", revision="8b403126fc14f14cfc99bb4cfa72ecbc129ea677", allow_patterns=["config.json", "model.safetensors"])'
./Start_AMIN.command
```

يفتح [الموقع المحلي](http://127.0.0.1:8000) عند جاهزية النموذج. إذا خصصت مسار تخزين Hugging Face، اضبط `AMIN_MLX_BASE` على مجلد النموذج المحمّل. شغّل الخادم على جهازك للاستخدام الفردي فقط.

## التجربة والتقييم

- [دليل التشغيل](LOCAL_AR.md) و[سيناريو استهلاك الطاقة وملفات العرض](demo/DEMO_AR.md).
- [بطاقة النموذج](MODEL_CARD.md) و[تقارير كولاب](reports/evaluation_report.md) و[نتائج الماك](mac_results/summary.json). تختلف طريقة التكميم بين البيئتين، وقد تختلف اقتراحات النموذج.
- على الماك أصاب النموذج المهمة في 15 من 18 حالة مصنّفة. نجحت 20 من 20 حالة بعد التأكيد المرجعي وتطبيق قواعد التحقق. حاكت الاختبارات الإرسال الخارجي داخليًا.
- يحفظ التطبيق إعدادات التحليلات الدورية في قاعدة SQLite محلية. يستبعد Git القاعدة من المستودع.

```sh
.venv/bin/python local_tests.py
.venv/bin/python demo/test_prompt.py
```

لإعادة تقييم النموذج الفعلي على الماك وتحديث نتائج `mac_results/`، شغّل `.venv/bin/python mac_model.py`.

## Original CUDA API workflow

The following instructions cover the original CUDA API, separate from the local Mac website. The Mac app disables external approval and only previews the compiled prompt.

1. Use compatible CUDA GPU and PyTorch (FP16); pip install -r requirements.txt.
2. Run python -c "from delivery_tests import tests; print(tests())" for offline tests.
3. Start: uvicorn server:app --host 127.0.0.1 --port 8000 ; open /docs.
   If NF4 incompatible, set AMIN_NF4=0 before launching.
4. POST /suggest {csv,request}; show local roles and intent. Independently confirm.
5. POST /preview {csv,request,roles,confirmed_intent,confirmed:true}. Do not auto-confirm based on model output.
6. If awaiting_approval, show safe_prompt. POST /approve {preview_id} only after explicit approval.
7. DELETE /preview/{preview_id} cancels. Approved workflow endpoints /workflows and /workflows/{workflow_id}/run support recurring local CSV analysis.
8. Server-side policy is fixed; real provider disabled by default. An approved transport callback can be injected via make_app. The notebook's Gemini judge is synthetic-only; do not use it with private inputs. No key in exported files.
9. This single-user local prototype has no production auth, tenant isolation, durable approval storage, or external code sandbox. Do not expose it to the internet. Never execute provider text automatically.
10. Selected model: original DPO in V8; newer research checkpoints are historical comparisons only. Closed templates cover 9 tasks, with confirmed intent/roles and rule recovery. No general arbitrary prompt sanitization.
11. Read MODEL_CARD.md, reports/evaluation_report.md, openapi.json and historical/.
