# Examen technique : compression de données

Interface Streamlit permettant de comparer 9 techniques de compression.

## Techniques
- Texte : Zlib, Zstandard, Lzip
- Image : AVIF, DjVu, VP8 (SSIM, MSE, PSNR)
- Audio : WMA, DTS, E-AC-3 (MSE, MAE, PSNR)

Pour chaque technique : taille et temps avant/après compression et décompression, résultat stocké en fichier .bin (dossier `sorties`).

## Lancer le projet
pip install streamlit numpy pillow pillow-avif-plugin scikit-image zstandard soundfile scipy
python -m streamlit run app.py

Prérequis : FFmpeg et DjVuLibre installés.

## Captures
Dossier `captures` (PDF : `captures/resultats.pdf`).
