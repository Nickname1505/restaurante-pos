# Restaurante POS

## Stack y alcance

- Frontend: React 19, TypeScript, Vite, CSS propio, React Context y rutas hash.
- Escritorio: Tauri 2/Rust. Vite escucha en `http://localhost:1420`.
- API: FastAPI/Python; datos en PostgreSQL mediante SQLAlchemy/Alembic; servicios en Docker Compose.
- La instalación de herramientas de diseño no autoriza un rediseño general. Empezar por una pantalla piloto cuando el usuario solicite cambios visuales.
- Conservar lógica, rutas, permisos, Context y llamadas a la API al hacer cambios visuales. No migrar PIN/autenticación a componentes nuevos como parte de un piloto de diseño.
- No introducir Tailwind ni otro framework CSS para usar estas skills.

## Skills y herramientas del proyecto

Las seis skills locales están en `.agents/skills/`. Sus repositorios y revisiones se fijan en `scripts/frontend-skills.json`; el instalador es `scripts/install-project-skills.ps1`. Las copias descargadas se excluyen de Git.

Elegir la herramienta según la tarea, sin ejecutar todas para cada cambio:

- `design-taste-frontend`: dirección visual de una pantalla existente. Adaptar el criterio al uso operativo del POS; no convertirlo en una landing, sustituir la app por `starter.html` ni imponer secciones de pantalla completa, fotografías o animaciones de marketing.
- `frontend-design`: componentes y pantallas nuevas con una dirección visual coherente con el POS.
- `modern-web-guidance`: consultar patrones web pertinentes antes de implementar cambios de UI. La CLI está instalada localmente: `npm run guidance -- search "responsive data table"` y `npm run guidance -- retrieve "<id>"`.
- `web-design-guidelines`: auditorías solicitadas, con hallazgos `archivo:línea`. Respetar si el usuario pidió únicamente un informe.
- `unslop`: pulir una pantalla existente. Se invoca con `$unslop` en Codex. Conservar los créditos/licencia incluidos en la skill.
- `playwright-cli`: verificar el frontend servido por Vite con `npm run browser -- <comando>`. Edge está disponible en este equipo; usar `--browser=msedge` al abrir una sesión si Chromium no está instalado.

## Astryx

Astryx es una biblioteca, no una séptima skill. `@astryxdesign/core`, el tema neutral y StyleX están instalados; la CLI está en devDependencies.

- Consultar `npm run astryx -- component <Nombre>` y `npm run astryx -- component --list` antes de usar una API.
- Adoptar componentes de forma gradual en la pantalla piloto. No reemplazar formularios ni tablas de toda la aplicación de una vez.
- No importar resets globales ni montar un proveedor global sin revisar su impacto sobre las pantallas existentes. La instalación inicial prepara paquetes y documentación; no cambia el diseño de la aplicación.
- Mantener el CSS propio. No añadir plugins Vite/StyleX si la distribución precompilada cubre el caso.

## Verificación

- `npm run skills:verify`: comprueba las seis instalaciones, revisiones registradas y hash de cada `SKILL.md`.
- `npm run build`: TypeScript y compilación Vite.
- `npm run test:auth`: regresiones existentes del frontend de autenticación.
- Las capturas o pruebas web deben usar la URL real de Vite. No asumir el puerto 5173.
- Las pruebas de navegador no demuestran que el binario Tauri ni las funciones nativas funcionen. Comprobar la misma pantalla en Tauri cuando haya cambios visuales o APIs nuevas.
- Usar APIs web ampliamente compatibles; verificar disponibilidad y alternativas para APIs recientes en los motores de las terminales objetivo (WebView2 en Windows).
- No utilizar datos ni cuentas reales para crear, modificar o eliminar registros durante pruebas de diseño.

La guía de instalación y adopción está en `docs/FRONTEND_SKILLS.md`.

## Referencia generada de Astryx

El bloque siguiente se aplica a código nuevo que adopte Astryx. No exige migrar el HTML/CSS existente, eliminar el CSS propio ni importar resets globales durante la instalación. Sus comprobaciones de tema y `doctor --built` corresponden a una futura pantalla que ya utilice la biblioteca; no sustituyen las pruebas de esta aplicación.

<!-- ASTRYX:START -->
Astryx v0.7.16 · 174 components
CLI: run every command as `npx astryx <cmd>` (shown below as `astryx ...`).

SETUP (once, in app entry e.g. main.tsx) — without these, components render unstyled:
  import "@astryxdesign/core/reset.css";
  import "@astryxdesign/core/astryx.css";

WORKFLOW — start every page from a template, never from scratch:
1. `astryx build "<idea>"` — names the template to scaffold from and the parts it lacks.
2. `astryx template <name> <path>` — scaffold it; keep its frame, gap and padding; replace the content.
3. `astryx template <Block>` for parts it lacks; `astryx component <Name>` to read props before using one.
Changing an existing page? Keep it: skip step 2 and add blocks/components inside its sections.
Before you deliver a build, run `astryx doctor --built <dir>`; don't deliver it if it fails.

RULES:
- No <div> — components handle all layout and spacing.
- Read `astryx docs layout` before changing a template's frame.
- Dense data = rows (Table, List/Item), not Card-wrapped lists. Badge = counts only.
- Style with component props first, then tokens (var(--color-*|--spacing-*|--radius-*)). No raw hex/px. No StyleX/Tailwind compiler here — don't use xstyle/utility classes directly. Some templates use StyleX and need a compiler plugin; see `astryx docs styling-overview`.
- THEMES: palettes and custom colors go through the theme, never :root overrides. To make or change a theme (colors, fonts, corners, spacing, a look from a picture), prefer the experimental theme editor over hand-written theme files: `astryx experimental theme editor new <name> --like neutral`, then `editor set <name> <thing> <value>` or `editor how "<what you want>"`; wire it with `astryx theme add <name>`; after each change look at it with `astryx experimental theme editor show <name> --png` and open the PNGs it writes (changes nothing in the app); a theme change is not done until you have looked at the pictures. In code, extend an imported theme to customize it; `theme eject <slug>` only forks source. See `astryx docs theme`.
- SELF-CHECK: re-read the file; replace any raw <div>/<span>, imported .css/@apply, or hardcoded #hex/px with the component or a token.

`astryx help` lists every command. Key ones beyond the workflow:
  search "<query>"   find any component / hook / doc / template
  discover <words>   integrations you could add
  docs <topic>       getting-started, principles, tokens, theme … (`astryx docs` lists all)
  docs cli           commands and API reference
  docs authoring     build an integration package, and every field it holds
  upgrade --from <old version> --apply   run after a dependency bump
<!-- ASTRYX:END -->
