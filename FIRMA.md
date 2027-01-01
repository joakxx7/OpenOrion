# Code signing policy · Política de firma

**Status / Estado:** OpenOrion releases are **not signed yet**. The project is getting ready to apply to the SignPath Foundation. This page will be updated when that changes. · Las versiones de OpenOrion **todavía no están firmadas**. El proyecto se está preparando para pedirle la firma a SignPath Foundation. Cuando cambie, se actualiza esta página.

## English

- **What will be signed:** only `ORION.exe` and `ORION-Setup.exe`, built from this repository. Third-party files inside the installer (Python, its libraries and Microsoft runtime files) keep their own signature, or none.
- **How it is built:** by the [GitHub Actions workflow](.github/workflows/armar.yml) in this repository, from the source code of a tagged version. Dependencies are pinned in `instalador/requisitos.txt`.
- **Committers and reviewers:** [@joakxx7](https://github.com/joakxx7). Every change proposed by anyone else is reviewed before it is merged.
- **Approvers:** [@joakxx7](https://github.com/joakxx7). Every release needs a manual approval before it is signed.
- **Privacy policy:** [PRIVACIDAD.md](PRIVACIDAD.md#english). What ORION does online on its own is listed there and can be turned off during installation.
- **Uninstalling:** from Windows Settings → Apps. It asks whether to keep or delete your data and models.
- **Report a problem:** see [SECURITY.md](SECURITY.md).

## Español

- **Qué se va a firmar:** solo `ORION.exe` y `ORION-Setup.exe`, armados desde este repositorio. Los archivos de otros que van adentro conservan su firma, si tienen.
- **Cómo se arma:** lo hace [GitHub Actions](.github/workflows/armar.yml) desde el código de cada versión, con las bibliotecas fijadas en `instalador/requisitos.txt`.
- **Quién cambia y quién aprueba:** [@joakxx7](https://github.com/joakxx7). Lo que proponga otra persona se revisa antes de sumarlo, y cada versión se aprueba a mano antes de firmarla.
- **Privacidad:** [PRIVACIDAD.md](PRIVACIDAD.md).
- **Mientras no haya firma:** cada versión publica la huella `sha256` de su instalador, para comprobar que el archivo es el mismo.
