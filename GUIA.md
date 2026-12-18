# @reto_en5: dejarla publicando sola

Son los mismos pasos que en la cuenta 1. La app de Meta y el token de GitHub se pueden reutilizar.

> ⚠️ Los tokens son como contraseñas: **no los pegues en el chat**. Van directamente en GitHub (paso 4).

## 1. Cuenta profesional (2 min)
En Instagram, con @reto_en5: **Configuración → Tipo de cuenta y herramientas → Cambiar a cuenta profesional → Creador**.
Como categoría, elige "Videojuegos" o "Entretenimiento".

## 2. Repositorio nuevo en GitHub (1 min)
En github.com: **+ → New repository**.
- Nombre: `retoen5`
- Visibilidad: **Public** (Instagram descarga los vídeos desde ahí)
- Sin README: déjalo vacío.

Cuando esté creado, avísame y lo subo yo.

## 3. Token de Instagram (5 min)
1. Entra en developers.facebook.com/apps y abre la app que ya hiciste para @menteenclaro4.
2. En el menú de la izquierda: **Casos de uso** → en «Administrar mensajes y contenido en Instagram», pulsa **Personalizar** → en la página «Configuración de la API con inicio de sesión de Instagram», ve al apartado **2 · Generar tokens de acceso**.
3. Pulsa **Añadir cuenta** e inicia sesión con **@reto_en5**. Acepta los permisos.
4. Pulsa **Generar token** junto a @reto_en5 y **cópialo** (empieza por `IG...`).

Si Meta pide añadir la cuenta como **probador de Instagram**:
- Hazlo en **Roles de la app**.
- Acepta la invitación desde Instagram en **Configuración → Apps y sitios web → Invitaciones de probador**.

## 4. Pegar los secretos en el repositorio `retoen5` (1 min)
Ve a **Settings → Secrets and variables → Actions → New repository secret** y crea estos dos:

| Nombre | Valor |
|---|---|
| `IG_TOKEN` | el token de Instagram del paso 3 |
| `GH_PAT` | el **mismo** token de GitHub de la cuenta 1, pero dale acceso también al repositorio `retoen5` (ver abajo) |

Para darle acceso al repositorio nuevo:
1. Ve a **Settings → Developer settings → Fine-grained tokens** y abre `renovar-token-ig`.
2. En **Repository access**, añade `retoen5`.
3. En **Permissions → Secrets**, déjalo en **Read and write**.

## 5. Listo
Avísame y lo compruebo yo. Publicará **un reto al día**, a una hora distinta cada día entre las 12:00 y las 22:30.
