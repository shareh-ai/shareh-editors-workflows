# Shareh editors' workflows

**[النسخة العربية ↓](#arabic)**

Claude Code commands for the Science Street (شارع العلوم) editors. You raw-cut, apply review comments and make reels by talking to Claude in the Claude desktop app. Claude hands back timeline files (XML) that you import into Adobe Premiere Pro, and for reels, finished vertical MP4s with captions. Premiere needs no plugin.

Everything happens inside the Claude app. You never open PowerShell or a command prompt: Claude runs every command itself and asks your permission first.

## 1. Before you start

All you need is **the Claude desktop app** (claude.ai/download), signed in with your team account, and Premiere Pro, which you already edit in.

You install nothing else yourself. Claude installs everything it needs, when you ask it to: Git, Python, ffmpeg and the speech model.

You also need:

- **The shared drive, reachable from your laptop.** It holds four folders:
  - the asset library: fonts, MOGRTs, LUTs and sound effects.
  - the videos folder.
  - the reference first cuts.
  - the reference finished videos.

  If you are not on the Science Street team, you do not have this drive. Make your own four folders before setup, because setup asks for their paths and checks them. The house-style frames and sounds are not in this repository.

## 2. Set up your laptop (once, about fifteen minutes)

1. **Choose where the tools go.** In the Claude app, open the **Code** tab and start a new session. When it asks for a folder, choose the folder where you keep your work, for example `D:\Shareh`.
2. **Ask Claude to get the tools.** Type:

   > Install Git if it is missing, then clone https://github.com/shareh-ai/shareh-editors-workflows.git into this folder

   Allow each step when it asks. The repository is public, so you do not need a GitHub account to get it.
3. **Open the tools' folder.** Start a **new session** in the Code tab and choose the new `shareh-editors-workflows` folder. Always use this folder from now on.
4. **Run setup.** Type `/shareh-setup` and press Enter. Setup does the following:
   - Installs Python and ffmpeg if they are missing. Allow each install when Claude asks.
   - Asks where the four shared folders are. Paste their paths.
   - Copies the house-style frames and sounds from the asset library.
   - Checks the laptop. It is done when every line says `OK`.

   If setup asks you to restart the Claude app (after it installs ffmpeg), quit the app fully and open it again. Then start a new session in `shareh-editors-workflows` and type `/shareh-setup` once more. It continues where it left off.

The first video you transcribe downloads the speech model, about 3 GB, so keep 20 GB free on the drive that holds the videos.

## 3. Using Claude Code

- **One session per video.** Start a new session in the Code tab for each video, in the `shareh-editors-workflows` folder. Keep using that session for the video's later rounds.
- **Commands start with `/`.** Type `/shareh-` and the list appears.
- **Plain words work too:** "I got comments", "the cut at 2:06 is too tight", "move the board picture two seconds later".
- **Claude asks before it does things.** When it asks permission to run a command or edit a file inside the video's folder, allow it. Don't allow anything you don't understand: ask Claude what it is for, or ask the lead.
- **Long steps take minutes.** Transcribing, measuring and rendering reels run for a while. Leave the app open and the laptop awake.
- **Read what it hands back.** Each command ends with a short summary and a report in the video's `out/` folder.

## 4. Editing a video

| Step | Type | You give | You get |
|---|---|---|---|
| New raw video | `/shareh-cut` | A name; then you fill the folders it creates and say "done" | `out/first-cut.xml` |
| The lead's comments are in | `/shareh-comments` | The comments: pasted, exported, or read from frame.io | `out/round-1.xml` and a report |
| You want changes | `/shareh-polish` | A sentence, such as "the cut at 2:06 is too tight" | The next `out/round-N.xml` |
| After sign-off | `/shareh-reels` | The final render, put in `5-final/` | One finished vertical MP4 per reel, in `out/reels/` |
| Joining finished videos | `/shareh-youtube` | The videos, in order | One timeline with them back to back |

**In Premiere:** File > Import, and choose the `.xml` from `out/`. The sequence and its clips appear in the Project panel.

**Working order:** ask Claude for changes first, and do hand work in Premiere last. Each new timeline is built from the previous one Claude wrote, so changes you make by hand in Premiere are not carried into it.

### A video's folder

`/shareh-cut` creates it inside the videos folder:

```
physics-07/
  1-raw/        camera files and the sound recorder's .wav
  2-assets/     made for this video: board pictures, VFX and 3D shots
  3-notes.md    instructor name and title, course, special requests
  4-comments/   the lead's comments, one file per round
  5-final/      the finished render, added after sign-off
  out/          what Claude hands back: timelines, reels and reports
```

The shared library stays where it is and is not copied in.

### What ends up in a timeline, and what is a marker

| In the timeline for real | A marker at the right moment, saying what to do |
|---|---|
| Cuts, including inside a clip | Motion graphics templates (MOGRTs) and their text |
| Board pictures and other images, scaled to the frame | Looks (LUTs) |
| Finished VFX and 3D shots | Camera switches after the first cut |
| Sound effects and music, with a volume | Volume changes on existing clips |

The timeline format cannot describe a MOGRT or a look, which is why those are markers. Do the markers by hand in Premiere: place the MOGRT from the Essential Graphics panel and fill its text, and apply the look with Lumetri Color.

### Every result is compared with the references

Each command that changes a video ends with a review against the team's references. The first cut is compared with the reference first cuts, and each round with the reference finished videos. The review is in `out/<timeline>-reference-review.md`. It says where the cut differs in pauses, silence, picture changes, loudness and speaking pace. Reels and joined YouTube videos are not compared.

## 5. Check on your first video

On your first video, check the following and tell the lead about anything that is off, with the video's folder:

1. Each timeline imports into Premiere without an error dialog.
2. Cuts are where the report says, and picture and sound stay in sync after them.
3. The first cut uses every camera, each in sync with the sound.
4. Images, shots and sounds link to their files (no "media offline"), and images fill the frame.
5. Sounds play in both channels, at the volume asked for.
6. Markers appear on the timeline with their text, including Arabic.
7. Each reel plays as a 1080x1920 MP4, the presenter framed, boards whole, captions readable.

## 6. Getting the newest tools

When the lead says the tools were updated, start a session in `shareh-editors-workflows` and type `/shareh-update`. Claude downloads the new version and checks the laptop. Then start a **new session**, so the updated commands are used. Your settings and the house-style media are kept.

## Known limits

- The first cut takes its sound from the sound recorder's `.wav` in `1-raw/` when there is one, lined up to the cameras. A stretch the recorder did not cover keeps the camera's sound.
- The first cut uses every camera. The centred one is the main camera, the wide shot is on the greeting, and the other angles are cutaways. To keep one camera, ask Claude for a one-camera first cut. It does not know who is on screen.
- A cut through a transition stops the round, and nothing is written.
- A shot's own sound is not placed, only its picture.
- Footage recorded at a variable frame rate (screen and game captures) can drift by a frame or two.

## For the lead

The lead's work also happens in the Claude app, in the `shareh-editors-workflows` folder.

- **Adding an editor:** the repository is public, so anyone can clone it without an invite. Give the editor access to the shared drive.
- **House-style frames and sounds:** these are kept out of the repository. From the laptop that has them, ask Claude: *"Publish the house-style media to the shared library"*. It runs `pipeline.housemedia publish`. Do it again after they change.
- **The house style:** `/shareh-style` learns it from five or six finished videos the team is happy with. Run it again when the style changes. Then ask Claude to commit and push, and tell the editors to run `/shareh-update`.
- **Media stays out of git.** Videos, audio, images and zips are ignored. Keep them on the shared drive.

---

<a id="arabic"></a>

<div dir="rtl" lang="ar">

# أدوات مونتاج شارع العلوم

دي أوامر Claude Code لفريق مونتاج شارع العلوم. حضرتك هتعمل الكت الأولاني، وتطبّق ملاحظات المراجعة، وتطلّع الريلز، وكل ده بالكلام مع Claude جوه تطبيق Claude على الكمبيوتر. Claude بيسلّمك ملفات تايملاين (XML) تفتحها في Adobe Premiere Pro، وفي الريلز بيسلّمك فيديوهات MP4 طولية جاهزة بالكابشن. البريمير مش محتاج أي إضافة (plugin).

كل الشغل بيتم جوه تطبيق Claude. حضرتك مش هتفتح PowerShell ولا Command Prompt خالص: Claude هو اللي بيشغّل كل الأوامر بنفسه، وبيستأذن حضرتك الأول.

## ١. قبل ما تبدأ

كل اللي حضرتك محتاجه هو **تطبيق Claude للكمبيوتر** (claude.ai/download) متسجّل فيه بحساب الفريق، والبريمير اللي حضرتك شغال عليه أصلاً.

مش هتنزّل أي حاجة تانية بنفسك. Claude بينزّل كل اللي محتاجه لما تطلب منه: Git و Python و ffmpeg وموديل تحويل الكلام لنص.

وهتحتاج كمان:

- **الدرايف المشترك يكون متاح من اللابتوب بتاعك.** فيه أربع فولدرات:
  - مكتبة الأصول (asset library): الخطوط والـ MOGRTs والـ LUTs والمؤثرات الصوتية.
  - فولدر الفيديوهات.
  - الكتات الأولانية المرجعية (reference first cuts).
  - الفيديوهات النهائية المرجعية (reference finished videos).

  لو حضرتك مش من فريق شارع العلوم، مش هيكون عندك الدرايف ده. اعمل الأربع فولدرات بتوعك قبل الإعداد، لأن الإعداد هيسألك على مكانهم ويتأكد منهم. صور ومؤثرات أسلوب الفريق مش موجودة في الـ repository.

## ٢. إعداد اللابتوب (مرة واحدة، حوالي ربع ساعة)

1. **اختار مكان الأدوات.** في تطبيق Claude افتح تبويب **Code** وابدأ session جديدة. لما يسألك على فولدر، اختار الفولدر اللي بتحفظ فيه شغلك، مثلاً `D:\Shareh`.
2. **اطلب من Claude ينزّل الأدوات.** اكتب:

   > Install Git if it is missing, then clone https://github.com/shareh-ai/shareh-editors-workflows.git into this folder

   ووافق على كل خطوة لما يستأذنك. الـ repository متاح للكل، فمش محتاج حساب على GitHub عشان تنزّله.
3. **افتح فولدر الأدوات.** ابدأ **session جديدة** في تبويب Code واختار الفولدر الجديد `shareh-editors-workflows`. من هنا ورايح استخدم الفولدر ده دايماً.
4. **شغّل الإعداد.** اكتب `/shareh-setup` ودوس Enter. الإعداد بيعمل الآتي:
   - بينزّل Python و ffmpeg لو مش موجودين. وافق على كل تنزيل لما Claude يستأذنك.
   - بيسألك فين الأربع فولدرات المشتركة. الصق المسار بتاع كل واحد.
   - بينسخ صور ومؤثرات الأسلوب الخاص بالفريق (house style) من مكتبة الأصول.
   - بيعمل فحص للابتوب، والإعداد بيخلص لما كل سطر يقول `OK`.

   لو الإعداد طلب منك تقفل تطبيق Claude وتفتحه تاني (بعد ما ينزّل ffmpeg)، اقفل التطبيق خالص وافتحه من جديد. بعدها ابدأ session جديدة في `shareh-editors-workflows` واكتب `/shareh-setup` تاني، وهيكمّل من مكان ما وقف.

أول فيديو هتحوّل كلامه لنص هينزّل موديل الكلام، وحجمه حوالي 3 جيجا، فخلّي على الأقل 20 جيجا فاضيين على الدرايف اللي عليه الفيديوهات.

## ٣. استخدام Claude Code

- **session لكل فيديو.** ابدأ session جديدة في تبويب Code لكل فيديو، جوه فولدر `shareh-editors-workflows`. وكمّل في نفس الـ session دي في الجولات اللي بعد كده للفيديو ده.
- **الأوامر بتبدأ بـ `/`.** اكتب `/shareh-` وهتظهر لك القايمة.
- **الكلام العادي بينفع برضه:** "وصلتني ملاحظات"، "القطع عند 2:06 ضيق"، "أخّر صورة السبورة ثانيتين".
- **Claude بيستأذن قبل ما يعمل أي حاجة.** لما يستأذن يشغّل أمر أو يعدّل ملف جوه فولدر الفيديو، وافق. ومتوافقش على أي حاجة مش فاهمها: اسأل Claude هي لزمتها إيه، أو اسأل المسؤول.
- **الخطوات الطويلة بتاخد دقايق.** تحويل الكلام لنص والقياس وتصدير الريلز بياخدوا وقت. سيب التطبيق مفتوح واللابتوب صاحي.
- **اقرا اللي بيسلّمهولك.** كل أمر بيخلص بملخص قصير وتقرير في فولدر `out/` بتاع الفيديو.

## ٤. مونتاج فيديو

| الخطوة | اكتب | حضرتك بتدّي | حضرتك بتاخد |
|---|---|---|---|
| فيديو خام جديد | `/shareh-cut` | اسم للفيديو، وبعدين تملا الفولدرات اللي بيعملها وتقول "done" | `out/first-cut.xml` |
| ملاحظات المسؤول وصلت | `/shareh-comments` | الملاحظات: لزق، أو ملف متصدّر، أو من frame.io | `out/round-1.xml` وتقرير |
| عايز تعديلات | `/shareh-polish` | جملة، زي "القطع عند 2:06 ضيق" | `out/round-N.xml` اللي بعده |
| بعد الموافقة النهائية | `/shareh-reels` | الريندر النهائي، في فولدر `5-final/` | فيديو MP4 طولي جاهز لكل ريل، في `out/reels/` |
| تجميع فيديوهات خلصانة | `/shareh-youtube` | الفيديوهات بالترتيب | تايملاين واحد فيه الفيديوهات ورا بعض |

**في البريمير:** File > Import، واختار ملف الـ `.xml` من `out/`. الـ sequence والكليبات بتاعتها هتظهر في الـ Project panel.

**ترتيب الشغل:** اطلب التعديلات من Claude الأول، والشغل اليدوي في البريمير يكون في الآخر. كل تايملاين جديد بيتبني على آخر تايملاين Claude كتبه، فأي تعديل عملته بإيدك في البريمير مش هيتنقل فيه.

### فولدر الفيديو

`/shareh-cut` بيعمله جوه فولدر الفيديوهات:

| الفولدر أو الملف | فيه إيه |
|---|---|
| `1-raw/` | ملفات الكاميرات وملف الـ `.wav` بتاع جهاز الصوت |
| `2-assets/` | الحاجات المعمولة للفيديو ده: صور السبورة، والـ VFX، واللقطات الـ 3D |
| `3-notes.md` | اسم المدرس ولقبه، والكورس، وأي طلبات خاصة |
| `4-comments/` | ملاحظات المسؤول، ملف لكل جولة |
| `5-final/` | الريندر النهائي، بيتحط بعد الموافقة |
| `out/` | اللي Claude بيسلّمه: تايملاينات وريلز وتقارير |

مكتبة الأصول المشتركة بتفضل مكانها، ومش بتتنسخ جوه فولدر الفيديو.

### إيه اللي بيتحط في التايملاين فعلاً، وإيه اللي بيبقى ماركر

| بيتحط في التايملاين فعلاً | ماركر في المكان الصح بيقولك تعمل إيه |
|---|---|
| القطعات، حتى جوه الكليب | قوالب الموشن جرافيك (MOGRTs) والنص بتاعها |
| صور السبورة وأي صور تانية، متظبطة على مقاس الكادر | الـ Looks (LUTs) |
| لقطات الـ VFX والـ 3D الجاهزة | تبديل الكاميرا بعد الكت الأولاني |
| المؤثرات الصوتية والموسيقى، بمستوى صوت محدد | تغيير مستوى الصوت على كليبات موجودة |

صيغة التايملاين مش بتقدر توصف الـ MOGRT ولا الـ Look، وعشان كده بيبقوا ماركرز. اعملهم بإيدك في البريمير: حط الـ MOGRT من الـ Essential Graphics panel واملا النص بتاعه، وطبّق الـ Look من Lumetri Color.

### كل نتيجة بتتقارن بالمراجع

كل أمر بيغيّر في فيديو بيخلص بمراجعة قصاد مراجع الفريق: الكت الأولاني بيتقارن بالكتات الأولانية المرجعية، وكل جولة بتتقارن بالفيديوهات النهائية المرجعية. المراجعة بتبقى في `out/<timeline>-reference-review.md`، وبتقول الكت مختلف فين في الوقفات والسكوت وتغيير الكادرات وعلو الصوت وسرعة الكلام. الريلز وفيديوهات اليوتيوب المجمّعة مش بتتقارن.

حضرتك مش مطلوب منك تحط أي مراجع: الإعداد بيسألك مرة واحدة على مكان فولدرات المراجع على الدرايف المشترك، وبعد كده كل الأوامر بتستخدمها لوحدها.

## ٥. راجع أول فيديو

في أول فيديو، راجع النقط دي، وأي حاجة مش مظبوطة بلّغ بيها المسؤول ومعاها فولدر الفيديو:

1. كل تايملاين بيتعمله Import في البريمير من غير أي رسالة خطأ.
2. القطعات في الأماكن اللي التقرير بيقولها، والصورة والصوت متزامنين بعدها.
3. الكت الأولاني مستخدم كل الكاميرات، وكل واحدة متزامنة مع الصوت.
4. الصور واللقطات والأصوات متوصّلة بملفاتها (مفيش "media offline")، والصور مالية الكادر.
5. الصوت شغال في القناتين، بالمستوى المطلوب.
6. الماركرز ظاهرة على التايملاين بالنص بتاعها، والعربي كمان.
7. كل ريل بيشتغل كـ MP4 مقاس 1080x1920، والمدرس في نص الكادر، والسبورة كاملة، والكابشن واضح.

## ٦. تحديث الأدوات

لما المسؤول يقولك إن الأدوات اتحدّثت، ابدأ session في `shareh-editors-workflows` واكتب `/shareh-update`. Claude هينزّل النسخة الجديدة ويفحص اللابتوب. بعدها ابدأ **session جديدة** عشان الأوامر المتحدّثة تشتغل. إعداداتك وصور ومؤثرات الأسلوب الخاص بالفريق بتفضل زي ما هي.

## حدود معروفة

- الكت الأولاني بياخد الصوت من ملف الـ `.wav` بتاع جهاز الصوت في `1-raw/` لو موجود، ومتزامن مع الكاميرات. أي جزء جهاز الصوت مسجّلهوش بيفضل بصوت الكاميرا.
- الكت الأولاني بيستخدم كل الكاميرات: الكاميرا اللي في النص هي الأساسية، واللقطة الواسعة على التحية في الأول، وباقي الزوايا كـ cutaways. لو عايز كاميرا واحدة بس، اطلب من Claude كت أولاني بكاميرا واحدة. هو مش بيعرف مين اللي ظاهر على الشاشة.
- لو فيه قطع جوه transition، الجولة بتقف ومفيش حاجة بتتكتب.
- الصوت الأصلي بتاع اللقطة مش بيتحط، الصورة بس.
- الفيديوهات المتسجّلة بـ frame rate متغيّر (تسجيلات الشاشة والألعاب) ممكن تزيح فريم أو اتنين.

## للمسؤول عن الفريق

شغل المسؤول برضه بيتم جوه تطبيق Claude، في فولدر `shareh-editors-workflows`.

- **إضافة مونتير:** الـ repository متاح للكل، فأي حد يقدر ينزّله من غير دعوة. ادّي المونتير صلاحية على الدرايف المشترك.
- **صور ومؤثرات الأسلوب الخاص بالفريق:** دي مش موجودة في الـ repository. من اللابتوب اللي عليه الملفات دي، قول لـ Claude: *"Publish the house-style media to the shared library"*، وهو هيشغّل `pipeline.housemedia publish`. كرّر ده لو الملفات اتغيرت.
- **أسلوب الفريق:** `/shareh-style` بيتعلّمه من خمس أو ست فيديوهات نهائية الفريق راضي عنها. شغّله تاني لو الأسلوب اتغيّر، وبعدها اطلب من Claude يعمل commit و push، وقول للمونتيرز يشغّلوا `/shareh-update`.
- **الميديا مش بتتحط على git.** الفيديوهات والصوت والصور والملفات المضغوطة كلها متجاهلة. خلّيها على الدرايف المشترك.

</div>
