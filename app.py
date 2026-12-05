import io
import os
import time
import zlib
import lzma
import tempfile
import subprocess

import numpy as np
import streamlit as st
import zstandard as zstd
from PIL import Image
import pillow_avif  # active le format AVIF dans Pillow
import soundfile as sf
from skimage.metrics import (
    structural_similarity,
    peak_signal_noise_ratio,
    mean_squared_error,
)

DOSSIER_SORTIE = "sorties"
os.makedirs(DOSSIER_SORTIE, exist_ok=True)

C44 = r"C:\Program Files (x86)\DjVuLibre\c44.exe"
DDJVU = r"C:\Program Files (x86)\DjVuLibre\ddjvu.exe"


# ======================= TEXTE =======================
def comp_zlib(data):
    return zlib.compress(data, 9)

def decomp_zlib(data):
    return zlib.decompress(data)

def comp_zstd(data):
    return zstd.ZstdCompressor(level=19).compress(data)

def decomp_zstd(data):
    return zstd.ZstdDecompressor().decompress(data)

def comp_lzip(data):
    return lzma.compress(data, format=lzma.FORMAT_ALONE, preset=9)

def decomp_lzip(data):
    return lzma.decompress(data, format=lzma.FORMAT_ALONE)

TECHNIQUES_TEXTE = {
    "Zlib": (comp_zlib, decomp_zlib),
    "Zstandard": (comp_zstd, decomp_zstd),
    "Lzip": (comp_lzip, decomp_lzip),
}

def traiter_texte(nom, data):
    comp, decomp = TECHNIQUES_TEXTE[nom]
    t0 = time.perf_counter()
    compresse = comp(data)
    t_comp = time.perf_counter() - t0

    chemin = os.path.join(DOSSIER_SORTIE, f"texte_{nom.lower()}.bin")
    with open(chemin, "wb") as f:
        f.write(compresse)

    t0 = time.perf_counter()
    restaure = decomp(compresse)
    t_decomp = time.perf_counter() - t0
    return compresse, restaure, t_comp, t_decomp, chemin


# ======================= IMAGE =======================
def comp_avif(img, qualite):
    buf = io.BytesIO()
    img.save(buf, format="AVIF", quality=qualite)
    return buf.getvalue()

def decomp_avif(data):
    im = Image.open(io.BytesIO(data))
    return im.convert("RGB")

def comp_vp8(img, qualite):
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=qualite, method=6)
    return buf.getvalue()

def decomp_vp8(data):
    im = Image.open(io.BytesIO(data))
    return im.convert("RGB")

def comp_djvu(img, qualite):
    with tempfile.TemporaryDirectory() as d:
        ppm = os.path.join(d, "in.ppm")
        djvu = os.path.join(d, "out.djvu")
        img.save(ppm, format="PPM")
        subprocess.run([C44, ppm, djvu], check=True, capture_output=True)
        with open(djvu, "rb") as f:
            return f.read()

def decomp_djvu(data):
    with tempfile.TemporaryDirectory() as d:
        djvu = os.path.join(d, "in.djvu")
        ppm = os.path.join(d, "out.ppm")
        with open(djvu, "wb") as f:
            f.write(data)
        subprocess.run([DDJVU, "-format=ppm", djvu, ppm], check=True, capture_output=True)
        im = Image.open(ppm).convert("RGB")
        im.load()
        return im

TECHNIQUES_IMAGE = {
    "AVIF": (comp_avif, decomp_avif, "avif"),
    "DjVu": (comp_djvu, decomp_djvu, "djvu"),
    "VP8": (comp_vp8, decomp_vp8, "vp8"),
}

def metriques_image(orig, restaure):
    a = np.array(orig.convert("RGB"))
    b = np.array(restaure.convert("RGB"))
    if a.shape != b.shape:
        b = np.array(restaure.convert("RGB").resize(orig.size))
    mse = mean_squared_error(a, b)
    psnr = peak_signal_noise_ratio(a, b, data_range=255)
    ssim = structural_similarity(a, b, channel_axis=2, data_range=255)
    return mse, psnr, ssim

def traiter_image(nom, img, qualite):
    comp, decomp, ext = TECHNIQUES_IMAGE[nom]

    t0 = time.perf_counter()
    compresse = comp(img, qualite)
    t_comp = time.perf_counter() - t0

    chemin = os.path.join(DOSSIER_SORTIE, f"image_{ext}.bin")
    with open(chemin, "wb") as f:
        f.write(compresse)

    t0 = time.perf_counter()
    restaure = decomp(compresse)
    t_decomp = time.perf_counter() - t0

    return compresse, restaure, t_comp, t_decomp, chemin


# ======================= AUDIO =======================
CODECS_AUDIO = {
    "WMA": ("wmav2", "wma", "192k"),
    "DTS": ("dca", "dts", "768k"),
    "E-AC-3": ("eac3", "eac3", "192k"),
}

def ffmpeg(args):
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + args,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)

def lire_wav(chemin):
    sig, sr = sf.read(chemin, dtype="float64", always_2d=True)
    return sig, sr

def traiter_audio(nom, octets, ext_entree):
    codec, ext, debit = CODECS_AUDIO[nom]
    with tempfile.TemporaryDirectory() as d:
        entree = os.path.join(d, "entree." + ext_entree)
        ref = os.path.join(d, "ref.wav")
        comp = os.path.join(d, "comp." + ext)
        rest = os.path.join(d, "rest.wav")
        with open(entree, "wb") as f:
            f.write(octets)

        # référence : WAV 16 bits 48 kHz stéréo (DTS et E-AC-3 exigent 48 kHz)
        ffmpeg(["-i", entree, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", ref])

        t0 = time.perf_counter()
        ffmpeg(["-i", ref, "-c:a", codec, "-strict", "-2", "-b:a", debit, comp])
        t_comp = time.perf_counter() - t0

        chemin_bin = os.path.join(DOSSIER_SORTIE, f"audio_{ext}.bin")
        with open(comp, "rb") as f:
            compresse = f.read()
        with open(chemin_bin, "wb") as f:
            f.write(compresse)

        t0 = time.perf_counter()
        ffmpeg(["-i", comp, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", rest])
        t_decomp = time.perf_counter() - t0

        a, sr = lire_wav(ref)
        b, _ = lire_wav(rest)
        with open(ref, "rb") as f:
            wav_ref = f.read()
        with open(rest, "rb") as f:
            wav_rest = f.read()

    # le codec ajoute un petit décalage : on compare sur la longueur commune
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    mse = float(np.mean((a - b) ** 2))
    mae = float(np.mean(np.abs(a - b)))
    psnr = float("inf") if mse == 0 else float(10 * np.log10(1.0 / mse))
    return compresse, wav_ref, wav_rest, t_comp, t_decomp, mse, mae, psnr, chemin_bin

# ======================= INTERFACE =======================

st.set_page_config(page_title="Compression de données", layout="wide")
st.title("Examen technique : compression de données")

type_donnee = st.sidebar.radio("Type de données", ["Texte", "Image", "Audio"])

if type_donnee == "Texte":
    nom = st.selectbox("Technique", list(TECHNIQUES_TEXTE.keys()))
    fichier = st.file_uploader("Choisir un fichier texte (.txt)", type=["txt"])
    texte_saisi = st.text_area("Ou saisir un texte ici", height=150)

    if st.button("Compresser et décompresser"):
        if fichier is not None:
            data = fichier.read()
        elif texte_saisi.strip():
            data = texte_saisi.encode("utf-8")
        else:
            st.warning("Choisis un fichier ou saisis un texte.")
            st.stop()

        compresse, restaure, t_comp, t_decomp, chemin = traiter_texte(nom, data)

        c1, c2, c3 = st.columns(3)
        c1.metric("Taille avant", f"{len(data)} octets")
        c2.metric("Taille après", f"{len(compresse)} octets")
        c3.metric("Taux de compression", f"{len(data) / len(compresse):.2f}x")

        c4, c5, c6 = st.columns(3)
        c4.metric("Temps de compression", f"{t_comp * 1000:.3f} ms")
        c5.metric("Temps de décompression", f"{t_decomp * 1000:.3f} ms")
        c6.metric("Sans perte ?", "Oui" if data == restaure else "Non")

        st.success(f"Fichier .bin enregistré : {chemin}")

        g, m, d = st.columns(3)
        g.subheader("Texte original")
        g.text_area("orig", data.decode("utf-8", errors="replace"), height=200, label_visibility="collapsed")
        m.subheader("Après compression (octets, hex)")
        m.text_area("comp", compresse[:300].hex(" "), height=200, label_visibility="collapsed")
        d.subheader("Après décompression")
        d.text_area("decomp", restaure.decode("utf-8", errors="replace"), height=200, label_visibility="collapsed")

elif type_donnee == "Image":
    nom = st.selectbox("Technique", list(TECHNIQUES_IMAGE.keys()))
    qualite = st.slider("Qualité (AVIF et VP8 seulement)", 1, 100, 50)
    fichier = st.file_uploader("Choisir une image", type=["png", "jpg", "jpeg", "bmp"])

    if fichier is not None:
        octets_orig = fichier.getvalue()
        img = Image.open(io.BytesIO(octets_orig)).convert("RGB")
        st.caption(f"Dimensions : {img.size[0]} x {img.size[1]} pixels")

        if st.button("Compresser et décompresser"):
            try:
                compresse, restaure, t_comp, t_decomp, chemin = traiter_image(nom, img, qualite)
            except Exception as e:
                st.error(f"Erreur : {e}")
                st.stop()

            mse, psnr, ssim = metriques_image(img, restaure)

            c1, c2, c3 = st.columns(3)
            c1.metric("Taille avant", f"{len(octets_orig)} octets")
            c2.metric("Taille après", f"{len(compresse)} octets")
            c3.metric("Taux de compression", f"{len(octets_orig) / len(compresse):.2f}x")

            c4, c5 = st.columns(2)
            c4.metric("Temps de compression", f"{t_comp * 1000:.1f} ms")
            c5.metric("Temps de décompression", f"{t_decomp * 1000:.1f} ms")

            c6, c7, c8 = st.columns(3)
            c6.metric("MSE", f"{mse:.4f}")
            c7.metric("PSNR", "infini (identique)" if np.isinf(psnr) else f"{psnr:.2f} dB")
            c8.metric("SSIM", f"{ssim:.4f}")

            st.success(f"Fichier .bin enregistré : {chemin}")

            g, m, d = st.columns(3)
            g.subheader("Image originale")
            g.image(img, use_container_width=True)
            m.subheader("Après compression (octets, hex)")
            m.text_area("comp", compresse[:300].hex(" "), height=250, label_visibility="collapsed")
            d.subheader("Après décompression")
            d.image(restaure, use_container_width=True)

else:
    nom = st.selectbox("Technique", list(CODECS_AUDIO.keys()))
    fichier = st.file_uploader("Choisir un fichier audio", type=["wav", "mp3", "flac", "ogg", "m4a"])
    if fichier is not None:
        st.audio(fichier.getvalue())
        ext_entree = fichier.name.split(".")[-1].lower()

        if st.button("Compresser et décompresser"):
            try:
                with st.spinner("Traitement en cours..."):
                    (compresse, wav_ref, wav_rest, t_comp, t_decomp,
                     mse, mae, psnr, chemin) = traiter_audio(nom, fichier.getvalue(), ext_entree)
            except Exception as e:
                st.error(f"Erreur : {e}")
                st.stop()

            c1, c2, c3 = st.columns(3)
            c1.metric("Taille avant (WAV)", f"{len(wav_ref)} octets")
            c2.metric("Taille après", f"{len(compresse)} octets")
            c3.metric("Taux de compression", f"{len(wav_ref) / len(compresse):.2f}x")

            c4, c5 = st.columns(2)
            c4.metric("Temps de compression", f"{t_comp * 1000:.1f} ms")
            c5.metric("Temps de décompression", f"{t_decomp * 1000:.1f} ms")

            c6, c7, c8 = st.columns(3)
            c6.metric("MSE", f"{mse:.3e}")
            c7.metric("MAE", f"{mae:.3e}")
            c8.metric("PSNR", "infini" if np.isinf(psnr) else f"{psnr:.2f} dB")

            st.success(f"Fichier .bin enregistré : {chemin}")

            g, m, d = st.columns(3)
            g.subheader("Audio original")
            g.audio(wav_ref, format="audio/wav")
            m.subheader("Après compression (octets, hex)")
            m.text_area("comp", compresse[:300].hex(" "), height=150, label_visibility="collapsed")
            d.subheader("Après décompression")
            d.audio(wav_rest, format="audio/wav")