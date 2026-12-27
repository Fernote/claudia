# Character packs

Claudia ships with one default character, **Claudia** (`avatar3d/chibi`). You can also create your
own characters as **packs** inside the `personajes/` folder. Claudia loads them at startup, adds them to the
menu and to voice, and wakes them by name.

- [English](#english)
- [Español](#español)

---

## English

### What is a pack?
A folder inside `personajes/` with two things:

```
personajes/<name>/
    personaje.json        <- the character's data
    chibi/                <- its images (same structure as avatar3d/chibi)
```

### `personaje.json`
```json
{
  "nombre":       "Sakura",
  "despierta":    "sakura",
  "personalidad": "You are Sakura, cheerful and curious. Answer in clear, short English.",
  "imagenes":     "chibi",
  "voz":          ""
}
```

| Key | Meaning |
|-----|---------|
| `nombre` | Shown in the menu and used to introduce itself. |
| `despierta` | Wake word: say its name and Claudia switches to this character. |
| `personalidad` | Its fixed personality (the text that shapes how it talks; goes into the prompt). |
| `imagenes` | Image folder, default `"chibi"`. |
| `voz` | Voice key in `config.json`. **Empty (`""`) = use Claudia's normal voice.** |

### Images (`chibi/`)
Use the **same structure and file names** as `avatar3d/chibi`. The minimum to be visible
is `reposo.png`. If an image is missing, the avatar falls back to the character's `reposo.png`.
See `avatar3d/chibi/` for the full list of names (e.g. `reposo.png`, `escuchando.png`,
`pensando.png`, `hablando_1.png`, `feliz_1.png`, `triste_1.png`, `duda.png`…).

> **Only Claudia's images come with the project** (plus the optional Miku and Teto image packs). No voices are bundled. Do not add copyrighted
> material you cannot share (see `CREDITS.md`).

### Switching characters
- **By voice:** say the character's name (`despierta`); Claudia wakes to that name and switches to it.
- **From the phone app menu** ("Character" section): every loaded character appears there.
- **Via config/state:** `estado.json` → `"personaje": "<key>"` (the key is the folder name, lowercase).

### Rules
- Claudia is the default character; no pack overrides her.
- Empty `voz` = Claudia's voice.
- Missing image = the character's `reposo`.
- Packs are read **at startup**: add your folder and restart Claudia.
- The `personajes/` folder is **git-ignored** (except `personajes/LEEME.txt`): your characters
  stay only on your PC.

### Create one in 4 steps
1. Create the `personajes/mycharacter/` folder and a `personaje.json` inside it (copy the example
   in `personajes/LEEME.txt`).
2. Edit `personajes/mycharacter/personaje.json` (name, wake word, personality).
3. Put your images in `personajes/mycharacter/chibi/` (start with `reposo.png`).
4. Restart Claudia and pick "MyCharacter" in the menu, or say its name.

---

## Español

Claudia trae un personaje de serie, **Claudia** (`avatar3d/chibi`). Además puedes crear tus
propios personajes como **paquetes** dentro de la carpeta `personajes/`. Claudia los carga al
arrancar, los suma al menú y a la voz, y los despierta por su nombre.

### ¿Qué es un paquete?
Una carpeta dentro de `personajes/` con dos cosas:

```
personajes/<nombre>/
    personaje.json        <- los datos del personaje
    chibi/                <- sus imágenes (misma estructura que avatar3d/chibi)
```

### `personaje.json`
```json
{
  "nombre":       "Sakura",
  "despierta":    "sakura",
  "personalidad": "Eres Sakura, alegre y curiosa. Respondes en español claro y en frases breves.",
  "imagenes":     "chibi",
  "voz":          ""
}
```

| Clave | Qué es |
|-------|--------|
| `nombre` | Cómo se muestra en el menú y cómo se presenta. |
| `despierta` | Palabra con la que se le llama por voz (si dices su nombre, cambia a ese personaje). |
| `personalidad` | Su carácter fijo. Es el texto que define cómo habla (va al *prompt*). |
| `imagenes` | Carpeta de imágenes. Por defecto `"chibi"`. |
| `voz` | Clave de voz de `config.json`. **Vacía (`""`) = usa la voz normal de Claudia.** |

### Imágenes (`chibi/`)
Usa la **misma estructura y los mismos nombres** que `avatar3d/chibi`. Lo mínimo para
verse es `reposo.png`. Si una imagen falta, el avatar usa el `reposo.png` del personaje.
Para ver la lista completa de nombres, mira `avatar3d/chibi/` (por ejemplo
`reposo.png`, `escuchando.png`, `pensando.png`, `hablando_1.png`, `feliz_1.png`, `triste_1.png`,
`duda.png`…).

> **El proyecto solo trae las imágenes de Claudia** (más los paquetes opcionales de Miku y Teto). No se incluyen voces. No subas material con
> derechos de autor que no puedas compartir (ver `CREDITS.md`).

### Cómo cambiar de personaje
- **Por voz:** decí el nombre del personaje (`despierta`); Claudia despierta con ese nombre y cambia a él.
- **Por el menú de la app** del celular (sección "Personaje"): aparece cada personaje cargado.
- **Por config/estado:** `estado.json` → `"personaje": "<clave>"` (la clave es el nombre de la
  carpeta, en minúsculas).

### Reglas
- Claudia es el personaje de serie: ningún paquete la reemplaza.
- `voz` vacía = la voz de Claudia.
- Imagen que falte = el `reposo` del personaje.
- Los paquetes se leen al **arrancar**: agregá tu carpeta y reiniciá Claudia.
- La carpeta `personajes/` **no se sube a git** (salvo `personajes/LEEME.txt`): tus personajes
  quedan solo en tu PC.

### Crear uno en 4 pasos
1. Creá la carpeta `personajes/mipersonaje/` y adentro un `personaje.json` (copiá el ejemplo de
   `personajes/LEEME.txt`).
2. Editá `personajes/mipersonaje/personaje.json` (nombre, despierta, personalidad).
3. Pon tus imágenes en `personajes/mipersonaje/chibi/` (empieza por `reposo.png`).
4. Reiniciá Claudia y elegí "MiPersonaje" en el menú, o decí su nombre.
