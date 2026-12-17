# الخطوات القادمة (Roadmap)

## 1. رفع المشروع على GitHub
1. أنشئ مستودع جديد باسم `frotta-transfer` على github.com (بدون README).
2. في مجلد المشروع:
```
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/USERNAME/frotta-transfer.git
git push -u origin main
```
3. من تبويب **Actions** تأكد إن البناء نجح (APK + exe).
4. لإصدار نسخة: `git tag v1.0.0 && git push origin v1.0.0` فتظهر في **Releases**.

## 2. اختبار على جهاز حقيقي (أول أولوية)
- جرّب النقل والتصدير على موبايل واحد على الأقل، وصلّح أي خطأ يظهر في سجل البرنامج.
- جرّب Android 11 و13 و14 لأن قيود التخزين والصلاحيات تختلف.

## 3. تحسينات مقترحة
- [ ] واجهة عربية كاملة (RTL) وتبديل اللغة
- [ ] شريط تقدم حقيقي لكل ملف أثناء `adb pull`
- [ ] اتصال لاسلكي (`adb pair` / `adb connect`)
- [ ] نقل من موبايل لموبايل (pull ثم push)
- [ ] استعادة جهات الاتصال والرسائل (Helper يستورد CSV)
- [ ] أيقونة للبرنامج (`--icon` في PyInstaller)
- [ ] إعادة كتابة الواجهة بـ PySide6 أو Flutter لشكل أحدث
- [ ] توقيع APK و exe بشهادة خاصة (يقلل تحذيرات Windows)
- [ ] اختبارات آلية لدالة تحليل `content query`
