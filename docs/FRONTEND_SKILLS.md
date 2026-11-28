# Herramientas frontend para Codex

Integración inicial basada en los tres documentos proporcionados el 17 de noviembre de 2026. Alcance: instalar seis skills en el proyecto, preparar Astryx y verificar herramientas. El rediseño y la elección de una pantalla piloto son una fase posterior.

La [revisión posterior con Docker encendido](SKILLS_ENVIRONMENT_REVIEW.md) contrasta las nuevas guías de MUSE, registra las 44 pruebas del backend y detalla los pendientes del contenedor activo.

## Instalación local de skills

| Skill | Repositorio | Uso |
| --- | --- | --- |
| design-taste-frontend | https://github.com/Leonxlnx/taste-skill | Dirección visual adaptada a pantallas del POS |
| frontend-design | https://github.com/anthropics/skills | Diseño de componentes y pantallas |
| modern-web-guidance | https://github.com/GoogleChrome/modern-web-guidance | Patrones y compatibilidad de la plataforma web |
| web-design-guidelines | https://github.com/vercel-labs/agent-skills | Auditoría de interfaz y accesibilidad |
| unslop | https://github.com/heydamir/unslop | Pulido de pantallas existentes |
| playwright-cli | https://github.com/microsoft/playwright-cli | Navegación, interacciones y capturas |

Las seis carpetas viven en `.agents/skills/`, solo para este proyecto. No se instalan plugins globales ni se duplican skills en el perfil del usuario. Codex podrá descubrirlas en el siguiente turno; si la interfaz no las muestra, abrir una nueva conversación del proyecto.

`scripts/frontend-skills.json` fija la revisión Git de cada fuente. El script utiliza el Skill Installer incluido en Codex y registra origen, revisión y SHA-256 de `SKILL.md` en cada instalación. Las copias descargadas están ignoradas por Git. La comprobación de hash cubre `SKILL.md`, no todos los recursos auxiliares de la skill.

Para verificar:

```powershell
npm run skills:verify
```

Para restaurar las skills en otra copia del repositorio, con Python 3.10+ y Codex:

```powershell
npm ci
npm run skills:install
```

Si Python no está en PATH, puede usarse el ejecutable integrado que Codex encuentre en sus dependencias de trabajo:

```powershell
npm run skills:install -- -PythonCommand "C:\ruta\a\python.exe"
```

El instalador requiere acceso a GitHub y permisos para escribir `.agents/skills/`. Se detiene al primer error y no sobrescribe instalaciones previas ni modificaciones locales. Para actualizar una revisión, revisar primero el cambio de origen y preparar una actualización explícita del manifiesto y de su copia local.

## Astryx y herramientas npm

Astryx se añade como dependencia de la aplicación con su tema neutral y StyleX. Su CLI, Playwright CLI, Playwright y Modern Web Guidance son herramientas locales de desarrollo, con versiones exactas en `package.json` y resolución en `package-lock.json`.

```powershell
npm run astryx -- component --list
npm run astryx -- component Button
npm run guidance -- search "responsive data table"
npm run browser -- --help
```

La instalación no monta un proveedor ni importa estilos globales de Astryx. Eso se hará al implementar una pantalla piloto, revisando el efecto del reset y el tema sobre el CSS actual. Los ejemplos de la documentación que importan `next/link` deben adaptarse a las rutas hash; este proyecto no usa Next.js.

## Verificación en navegador

El puerto del proyecto es **1420**, configurado por Vite y Tauri.

```powershell
# Terminal 1
npm run dev

# Terminal 2: Edge instalado en Windows
npm run browser -- open http://localhost:1420 --browser=msedge
npm run browser -- snapshot
npm run browser -- screenshot
npm run browser -- close
```

La API debe estar disponible para los flujos autenticados. Las pruebas visuales iniciales pueden comprobar los estados de carga/error sin modificar el backend. Usar exclusivamente datos de prueba para operaciones de escritura.

La skill Unslop incluye utilidades que esperan el navegador Chromium de Playwright. Para habilitarlas:

```powershell
npm run browser:install
```

ffmpeg es opcional y solo hace falta para funciones de video o determinados procesamientos de imágenes. No se instala globalmente con esta integración.

El comando `npx playwright init-skills --loop=codex` del documento recibido no se utiliza: la skill se obtiene de su repositorio oficial con Skill Installer; la distribución actual de Playwright CLI documenta `playwright-cli install --skills`. No es necesario ejecutar ambos métodos.

## Primera adopción visual

1. Elegir una pantalla piloto con el usuario y registrar una captura inicial.
2. Consultar solo las skills pertinentes y definir tokens CSS para esa pantalla.
3. Adoptar unos pocos componentes Astryx donde aporten valor, sin migrar PIN ni autenticación.
4. Auditar, priorizar hallazgos y aplicar el pulido acordado.
5. Ejecutar `npm run build`, `npm run test:auth` y verificar interacciones/capturas en navegador.
6. Comprobar la misma pantalla en Tauri antes de extender la adopción.

Estas tareas no requieren cambiar FastAPI, PostgreSQL, migraciones, Docker, Rust, permisos ni lógica de autenticación.

## Dependencias revisadas durante la instalación

Se aplicaron parches compatibles de desarrollo: Vite pasó de 8.3.0 a 8.3.8 y se actualizaron dependencias de mapas de código y compilación dentro de los rangos existentes. No se aplicó `npm audit fix --force`.

El informe de npm conserva **7 avisos altos**, todos derivados de `picomatch`, compartido por herramientas de Vite y la CLI de Astryx mediante `jscodeshift`. Al revisar la instalación, la versión publicada más reciente era 4.0.7 y el [aviso GHSA-fc5q-39xc-vjpf](https://github.com/advisories/GHSA-fc5q-39xc-vjpf) no tenía una versión corregida. Los 7 avisos corresponden al paquete afectado y a sus consumidores, no a siete fallos independientes. Las herramientas afectadas son dependencias de desarrollo; no se ha demostrado exposición en la aplicación empaquetada. Revisar de nuevo con `npm audit` antes de actualizar herramientas y evitar patrones glob procedentes de fuentes no confiables.

## Verificación de la integración inicial

- Las seis skills pasaron la comprobación de instalación y hashes.
- `npm run build` compiló con Vite 8.3.8.
- `npm run test:auth` pasó sus cuatro pruebas existentes.
- La consulta de componentes de Astryx y la búsqueda de Modern Web Guidance respondieron desde las herramientas locales. Un botón Astryx dentro del tema neutral pasó una comprobación de importación y renderizado con React.
- Playwright CLI abrió el frontend en Edge, guardó una captura e interactuó con el botón de reintento. La API local no estaba iniciada: se verificó el estado de servidor no disponible, no flujos autenticados ni funciones nativas de Tauri.
- La captura y el árbol accesible están en `.playwright-cli/skills-setup.png` y `.playwright-cli/skills-setup.yml` (artefactos locales ignorados por Git).
- Chromium y su variante headless se descargaron en la caché de Playwright. La CLI pudo iniciar y cerrar una sesión de Chromium en una página en blanco; esto habilita el navegador que esperan las utilidades de captura de Unslop. El ffmpeg descargado por Playwright es privado de esa herramienta y no equivale a instalar ffmpeg globalmente para los videos de Unslop.

En el entorno de Codex utilizado, el sandbox impedía la conexión de loopback. Para la prueba de navegador fue necesario ejecutar tanto Vite como Playwright con la autorización de ejecución fuera del sandbox. La sesión de Edge y el servidor temporal se cerraron después de verificar.
