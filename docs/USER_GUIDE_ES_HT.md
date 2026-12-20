# Resumen en español / Rezime an kreyòl ayisyen

> **Estos son resúmenes.** / **Sa yo se rezime.**
> La guía completa está en inglés: [USER_GUIDE.md](USER_GUIDE.md).
> Gid konplè a an angle: [USER_GUIDE.md](USER_GUIDE.md).
> Preguntas frecuentes: [FAQ.md](FAQ.md). / Kesyon yo poze souvan: [FAQ.md](FAQ.md).

---

## Español (resumen)

### Qué hace la app

La app ayuda a manejar Páginas de Facebook. También puede publicar en una
cuenta de Instagram vinculada.

Creas un **agente** (también llamado **influencer**). Tiene su tema, su voz y
su estilo. Escribe publicaciones. Hace imágenes y videos con plantillas.
Publica según un horario. Ayuda con los comentarios.

Tú mandas. Eliges las Páginas. Eliges el tema. Eliges cuántas veces publica.
Puedes pausar un agente cuando quieras.

**Dos controles importantes:**

1. **El control de calidad (self-judge) siempre funciona.** No se puede apagar.
   Bloquea publicaciones débiles: una diapositiva de carrusel con solo un
   título, un video con subtítulos pero sin imagen real, subtítulos demasiado
   rápidos, y publicaciones casi iguales a una reciente.
2. **Tu aprobación es opcional y viene APAGADA.** Por defecto, el agente publica
   solo después del control de calidad. Esto se llama modo autónomo. Si quieres
   aprobar cada publicación, enciende la aprobación en ese agente. No supongas
   que una persona aprueba si no lo encendiste.

### Primeros pasos

1. Inicia sesión.
2. Sigue la lista **Getting started** si aparece.
3. Conecta una Página de Facebook.
4. Crea tu primer agente.
5. Elige tema, voz, plantillas y horarios.
6. Haz una publicación de prueba en el **Studio**. Mírala con tus propios ojos.
7. Revisa las primeras publicaciones reales en Facebook.

Consejo: empieza con una Página y un agente. Enciende la aprobación los
primeros días. Apágala cuando confíes en el agente.

### Conectar Facebook e Instagram

Ve a **Pages → Connect**. Usa **Connect with Facebook**. Inicias sesión en la
página de Facebook. La app nunca ve tu contraseña. Lee el panel **"What you
are granting"** antes de hacer clic. Dice en palabras simples qué puede hacer
la app: ver tus Páginas, leer publicaciones y comentarios, publicar por ti,
responder comentarios si lo permites, y publicar en el Instagram vinculado.

Instagram debe ser cuenta **profesional** y estar **vinculada a tu Página**.
Los agentes nuevos publican en Instagram por defecto. Los agentes viejos quedan
apagados hasta que lo enciendas. Si el texto es muy largo para Instagram, la
app lo acorta y lo marca.

Si una Página deja de funcionar, **reconéctala** en **Pages**. Tu agente y tus
ajustes se quedan. Si **desconectas** una Página, el token se borra enseguida.

**Límite de Meta:** Meta debe aprobar la app antes de que personas sin rol en
la app puedan usar Facebook Login. Hasta entonces, solo administradores,
desarrolladores y probadores pueden usarlo. Los demás pueden usar el token
manual. Algunas funciones están bloqueadas hasta que Meta apruebe más
permisos: mensajes privados por palabra clave, números de Instagram y
seguimiento de competidores. La app las marca como bloqueadas. No inventa
datos.

### Agentes, plantillas y Studio

Cada agente tiene Páginas que alimenta, tema, voz, frecuencia de publicación,
plantillas, ajustes de comentarios y ajuste de aprobación. Puedes pausarlo en
cualquier momento.

Plantillas por familia: **Quote / image** (unas 28), **Carousel** (diapositivas;
cada una debe llevar texto real, no solo título), **Video** (unos 6, con imagen
real), **Motion** (unos 12; algunos necesitan tus propias fotos) y **Story**
(unas 5).

En el **Studio** haces una publicación a mano: escribes, eliges plantilla,
generas texto con IA, subes tu foto o video (máximo 16 MB), agregas subtítulos,
ves la vista previa exacta, y publicas, programas o guardas borrador.

### Calendario

El **Calendar** muestra publicaciones por mes o semana. Arrastra o toca para
mover. La app avisa si hay choques de horario. Las horas usan tu zona horaria.
Puedes aprobar, programar o borrar muchas a la vez. Las **series** (parte 1,
2, 3) se programan espaciadas. Las partes vacías nunca se programan.

### Comentarios y respuesta automática

En **Comments** lees comentarios, ves la respuesta sugerida, la editas o
escribes la tuya.

**La respuesta automática viene APAGADA.** Nada responde solo hasta que la
enciendas. Necesitas dos cosas: activar auto-reply en el agente y crear reglas
(qué tipos de comentario, palabras bloqueadas). Cada respuesta pasa el control
de calidad. Hay un límite por hora. Todo queda registrado.

### Analytics honestos

**Analytics** muestra me gusta, comentarios, compartidos, vistas y seguidores.

Regla de honestidad: si un número aún no se midió, dice **"not measured yet"**
(aún no medido). No muestra cero. Cero sería mentira. Los números de Instagram
dicen "not measured yet" hasta que Meta apruebe ese permiso. El mejor horario
para publicar necesita datos suficientes; si no, la app lo dice.

### Ajustes de IA (opciones gratis)

En **Account → AI** eliges cómo se genera el texto:

- **Server default:** lo que preparó el operador. Nada que hacer.
- **Muse gateway:** sin clave. Los pedidos hacen cola. Puede tardar de segundos
  a minutos. Bueno para publicaciones programadas. Lento para trabajo instantáneo.
- **Gemini (clave gratis):** Google AI Studio tiene nivel gratis.
- **Groq (clave gratis):** muy rápido, nivel gratis, sin tarjeta.
- **OpenAI** y **Anthropic:** tu propia clave. Pueden cobrarte. Revisa sus precios.

Tu clave se guarda cifrada y se muestra oculta. Solo se usa para tu cuenta.
Los niveles gratis tienen límites diarios. Si llegas al límite, la generación
pausa hasta que se reinicia. La voz de los videos usa un servicio gratis por
defecto. Si la narración falla, la app lo dice. No entrega un video mudo como
si tuviera voz.

La app está hecha para servicios gratis o baratos. El servidor gratis duerme
cuando no se usa. La primera acción puede tardar unos 40 segundos. Es el
servidor despertando, no un fallo de tu publicación.

### Límites diarios, notificaciones, copia de seguridad

Límites por defecto: 100 textos y 25 imágenes por día. Se reinician a medianoche
en tu zona horaria. Los intentos cuentan. Solo un admin puede subirlos.

Las **notificaciones** avisan: publicación hecha, publicación fallida, fallo de
Instagram (con el motivo), comentario que necesita respuesta, problema de token
y cuota casi llena o llena. Para Instagram, usa **Retry Instagram**. Solo
reintenta Instagram. Facebook nunca se publica dos veces. Revisa Instagram
antes de reintentar.

**Exportar** tu workspace guarda agentes, referencias de Páginas, publicaciones,
comentarios, ajustes y una lista de medios (archivos incluidos hasta 3 MiB).
Nunca incluye tokens ni claves de IA. Para restaurar: reconecta las Páginas,
guarda tus claves otra vez e importa el archivo. Los agentes importados empiezan
**pausados**. Las publicaciones programadas vuelven como borradores. Nada se
republica solo.

Almacenamiento de medios: 32 MiB por archivo, 350 MiB en total, 175 MiB por
usuario. Si se llena, las subidas nuevas se rechazan con un mensaje claro. Nada
se borra a escondidas.

### Tus datos

Desconectar una Página borra su token enseguida. Para borrar tus datos, sigue la
página **Data Deletion** o escribe al contacto que muestra. Se borra dentro de
30 días de una solicitud verificada. Las publicaciones ya hechas en Facebook o
Instagram se quedan allí. Bórralas allí si quieres. El contenido puede ser
generado por IA según tus instrucciones. Tú eres responsable de lo que publican
tus Páginas.

---

## Kreyòl ayisyen (rezime)

### Kisa aplikasyon an fè

Aplikasyon an ede w jere Paj Facebook. Li ka poste tou sou yon kont Instagram ki
konekte ak Paj la.

Ou kreye yon **ajan** (yo rele l **influencer** tou). Li gen sijè pa l, vwa pa l,
stil pa l. Li ekri post. Li fè imaj ak videyo ak template. Li poste dapre orè
ou chwazi. Li ede w ak kòmantè yo.

Se ou ki chèf. Ou chwazi Paj yo. Ou chwazi sijè a. Ou chwazi konbyen fwa li
poste. Ou ka mete yon ajan sou poz nenpòt lè.

**De kontwòl enpòtan:**

1. **Kontwòl kalite a (self-judge) toujou mache.** Ou pa ka etenn li. Li bloke
   post ki fèb: yon slide carousel ki gen tit sèlman, yon videyo ki gen soutit
   men ki pa gen vrè imaj, soutit ki pase twò vit, epi post ki prèske menm ak
   yon post resan.
2. **Apwobasyon w se yon chwa, epi li ETENN pa defo.** Pa defo, ajan an poste
   pou kont li apre kontwòl kalite a pase. Yo rele sa mòd otonòm. Si w vle
   apwouve chak post anvan, limen apwobasyon an sou ajan sa a. Pa sipoze yon
   moun apwouve post yo si w pa t limen l.

### Premye etap yo

1. Konekte sou kont ou.
2. Swiv lis **Getting started** la si l parèt.
3. Konekte yon Paj Facebook.
4. Kreye premye ajan w.
5. Chwazi sijè, vwa, template ak orè.
6. Fè yon post tès nan **Studio** a. Gade l ak pwòp je w.
7. Tcheke premye vrè post yo sou Facebook menm.

Konsèy: kòmanse ak yon Paj ak yon ajan. Limen apwobasyon an premye jou yo.
Etenn li lè w fin fè ajan an konfyans.

### Konekte Facebook ak Instagram

Ale nan **Pages → Connect**. Itilize **Connect with Facebook**. Ou konekte sou
paj Facebook la menm. Aplikasyon an pa janm wè modpas ou. Li panèl **"What you
are granting"** la anvan w klike. Li di w an mo senp kisa aplikasyon an ka fè:
wè Paj ou yo, li post ak kòmantè, poste pou ou, reponn kòmantè si w pèmèt li,
epi poste sou Instagram ki konekte a.

Instagram dwe yon kont **pwofesyonèl**, epi li dwe **konekte ak Paj ou a**.
Nouvo ajan yo poste sou Instagram pa defo. Ansyen ajan yo rete etenn jiskaske w
limen l. Si tèks la twò long pou Instagram, aplikasyon an rakousi l epi li make
sa.

Si yon Paj sispann mache, **rekonekte l** nan **Pages**. Ajan w ak regleman w yo
rete. Si w **dekonekte** yon Paj, token an efase menm moman an.

**Limit Meta:** Meta dwe apwouve aplikasyon an anvan moun ki pa gen wòl nan
aplikasyon an ka itilize Facebook Login. Jiskaske sa fèt, se sèlman admin,
devlopè ak testè ki ka itilize l. Lòt moun ka itilize token manyèl la. Gen
fonksyon ki bloke jiskaske Meta apwouve plis pèmisyon: mesaj prive ak mo kle,
chif Instagram, epi swiv Paj konpetitè. Aplikasyon an make yo kòm bloke. Li pa
envante chif.

### Ajan, template ak Studio

Chak ajan gen Paj li nouri, sijè, vwa, konbyen fwa li poste, template, regleman
kòmantè ak regleman apwobasyon. Ou ka mete l sou poz nenpòt lè.

Template yo pa fanmi: **Quote / image** (anviwon 28), **Carousel** (slide; chak
slide dwe gen vrè tèks, pa tit sèlman), **Video** (anviwon 6, ak vrè imaj),
**Motion** (anviwon 12; genyen ki bezwen pwòp foto w) epi **Story** (anviwon 5).

Nan **Studio** a, ou fè yon post alamen: ou ekri, ou chwazi template, ou jenere
tèks ak IA, ou voye foto oswa videyo w (16 MB maksimòm), ou mete soutit, ou
gade rezilta egzak la, epi ou poste, ou pwograme, oswa ou sove l kòm bouyon.

### Kalandriye

**Calendar** la montre post yo pa mwa oswa pa semèn. Trennen yon post oswa
manyen l pou w deplase l. Aplikasyon an avèti w si de post twò pre. Lè yo se
lè zòn ou. Ou ka apwouve, pwograme oswa efase anpil post an menm tan. **Seri**
yo (pati 1, 2, 3) pwograme ak espas ant yo. Pati ki vid pa janm pwograme.

### Kòmantè ak repons otomatik

Nan **Comments**, ou li kòmantè, ou wè repons IA a pwopoze, ou korije l oswa ou
ekri pa w.

**Repons otomatik ETENN pa defo.** Anyen pa reponn pou kont li jiskaske w limen
l. Ou bezwen de bagay: limen auto-reply sou ajan an, epi kreye règ (ki kalite
kòmantè, mo pou bloke). Chak repons pase kontwòl kalite a. Gen yon limit pa è.
Tout bagay ekri nan jounal la pou w ka wè kisa ki te voye.

### Analytics onèt

**Analytics** montre like, kòmantè, pataj, vi (impressions) ak kantite moun k ap
swiv Paj la.

Règ onètete a: si yon chif poko mezire, li di **"not measured yet"** (poko
mezire). Li pa montre zewo. Zewo ta se manti. Chif Instagram yo di "not measured
yet" jiskaske Meta apwouve pèmisyon sa a. Pi bon lè pou poste bezwen ase done;
si done pa ase, aplikasyon an di w sa.

### Regleman IA (opsyon gratis)

Nan **Account → AI**, ou chwazi kijan tèks la jenere:

- **Server default:** sa operatè a te prepare. Ou pa gen anyen pou w fè.
- **Muse gateway:** san kle. Demann yo fè liy. Li ka pran kèk segonn rive kèk
  minit. Li bon pou post pwograme. Li lan pou travay ou vle menm moman an.
- **Gemini (kle gratis):** Google AI Studio gen yon nivo gratis.
- **Groq (kle gratis):** li rapid anpil, nivo gratis, san kat.
- **OpenAI** ak **Anthropic:** pwòp kle w. Yo ka fè w peye. Tcheke pri yo anvan.

Kle w sove an sekirite epi li parèt kache. Yo itilize l sèlman pou kont ou.
Nivo gratis yo gen limit chak jou. Si w rive nan limit la, jenerasyon an poz
jiskaske l rekòmanse. Vwa videyo yo itilize yon sèvis gratis pa defo. Si narasyon
an echwe, aplikasyon an di w sa. Li pa ba w yon videyo san vwa tankou li te gen
vwa.

Aplikasyon an fèt pou sèvis gratis oswa bon mache. Sèvè gratis la dòmi lè l pa
ap travay. Premye aksyon an ka pran anviwon 40 segonn. Se sèvè a k ap reveye,
se pa post ou ki echwe.

### Limit chak jou, notifikasyon, sovgad

Limit pa defo: 100 tèks ak 25 imaj pa jou. Yo rekòmanse a minwi nan zòn lè w.
Tantativ yo konte, pa sèlman sa ki reyisi. Se sèlman yon admin ki ka monte
limit yo.

**Notifikasyon** yo avèti w: post la fèt, post la echwe, Instagram echwe (ak
rezon an), kòmantè ki bezwen repons, pwoblèm token, epi kota prèske fini oswa
fini. Pou Instagram, itilize **Retry Instagram**. Li reeseye Instagram sèlman.
Facebook pa janm poste de fwa. Tcheke Instagram anvan w reeseye.

**Ekspòte** workspace ou a sove ajan, referans Paj, post, kòmantè, regleman ak
lis medya (fichye yo ladan l jiska 3 MiB). Li pa janm gen token oswa kle IA.
Pou w restore: rekonekte Paj yo, sove kle IA w yo ankò, epi enpòte fichye a.
Ajan enpòte yo kòmanse **sou poz**. Post ki te pwograme yo retounen kòm bouyon.
Anyen pa reposte pou kont li.

Depo medya: 32 MiB pa fichye, 350 MiB an total, 175 MiB pa itilizatè. Si l plen,
nouvo fichye yo refize ak yon mesaj klè. Anyen pa efase an kachèt.

### Done w yo

Dekonekte yon Paj efase token li menm moman an. Pou efase done w, swiv paj
**Data Deletion** la oswa ekri kontak ki parèt la. Yo efase yo nan 30 jou apre
yon demann verifye. Post ki deja sou Facebook oswa Instagram rete la. Efase yo
la si w vle. Kontni an ka jenere pa IA dapre enstriksyon w. Se ou ki responsab
sa Paj ou yo poste.
