import img2pdf

noms = [
    "texte_zlib.png.jpg", "texte_zstandard.png.jpg", "texte_lzip.png.jpg",
    "image_avif.png.jpg", "image_djvu.png.jpg", "image_vp8.png.jpg",
    "audio_wma.png.jpg", "audio_dts.png.jpg", "audio_eac3.png.jpg",
]

images = []
for n in noms:
    with open("captures/" + n, "rb") as f:
        images.append(f.read())

with open("captures/resultats.pdf", "wb") as f:
    f.write(img2pdf.convert(images))

print("PDF créé : captures/resultats.pdf")