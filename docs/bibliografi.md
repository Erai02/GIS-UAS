# Bibliografi Terverifikasi dan Matriks Adaptasi Metodologi

Dokumen ini memisahkan secara jelas: (1) artikel acuan dosen dari `gis_smt7 salinan.pdf`, (2) referensi ilmiah utama (> 10 rujukan), (3) sumber dataset resmi, (4) dokumentasi perangkat lunak, dan (5) matriks adaptasi metodologi terhadap artikel acuan.

---

## 1. Artikel acuan dosen (`gis_smt7 salinan.pdf`, hlm. 1)

1. **[A1]** Bachriwindi, W., dkk. (2019). Implementation of Web-Based Weighted Product Use Decision Support System to Determine the Post-Disaster Damage and Loss. *Journal of Physics: Conference Series*, 1413.
2. **[A2]** Almais, A. T. W., dkk. (2023). Principal Component Analysis-Based Data Clustering for Labeling of Level Damage Sector in Post-Natural Disasters. *IEEE Access*, 11.
3. **[A3]** Almais, A. T. W., dkk. (2023). SASSD: A Smart Assessment System for Sector Damage Post-Natural Disaster Using Artificial Neural Networks. *COSITE 2023*, IEEE.
4. **[A5]** Almais, A. T. W., dkk. (2024). Characterization of Structural Building Damage in Post-Disaster Using GLCM-PCA Analysis Integration. *IEEE Access*, 12.
5. **[A6]** Almais, A. T. W., dkk. (2025). Assessment of Post-Disaster Building Damage Levels Using Back-Propagation Neural Network Prediction Techniques. *International Journal on Informatics Visualization (JOIV)*, 9(3).

*(Catatan: Nomor [A4] tidak tercantum pada lembar PDF UAS; penomoran mempertahankan label asli dosen A1, A2, A3, A5, A6.)*

---

## 2. Referensi ilmiah utama (MCDA, Transportasi, Penginderaan Jauh & Spasial)

6. **AASHTO** (2018). *A Policy on Geometric Design of Highways and Streets* (7th ed.). Washington, DC: American Association of State Highway and Transportation Officials. *(Dasar fungsional area konflik persimpangan untuk C5.)*
7. **Badan Standardisasi Nasional** (2004). *SNI 03-1733-2004: Tata Cara Perencanaan Lingkungan Perumahan di Perkotaan*. Jakarta: BSN. *(Dasar klasifikasi kepadatan penduduk perkotaan untuk C2.)*
8. **Breiman, L.** (2001). Random forests. *Machine Learning*, 45(1), 5–32. https://doi.org/10.1023/A:1010933404324 *(Classifier Random Forest Tahap 5.)*
9. **Cortes, C., & Vapnik, V.** (1995). Support-vector networks. *Machine Learning*, 20(3), 273–297. https://doi.org/10.1007/BF00994018 *(Classifier Support Vector Machine Tahap 5.)*
10. **Daniels, R., & Mulley, C.** (2013). Explaining walking distance to public transport: The dominance of public transport supply. *Journal of Transport and Land Use*, 6(2), 5–20. https://doi.org/10.5198/jtlu.v6i2.308 *(Dasar jarak jalan kaki menuju titik naik-turun angkutan untuk C1.)*
11. **El-Geneidy, A., Grimsrud, M., Wasfi, R., Tétreault, P., & Surprenant-Legault, J.** (2014). New evidence on walking distances to transit stops: Identifying redundancies and gaps using variable service areas. *Transportation*, 41(1), 193–211. https://doi.org/10.1007/s11116-013-9508-z *(Referensi radius jangkauan jalan kaki C1.)*
12. **Foody, G. M.** (2004). Thematic map comparison: Evaluating the statistical significance of differences in classification accuracy. *Photogrammetric Engineering & Remote Sensing*, 70(5), 627–633. https://doi.org/10.14358/PERS.70.5.627 *(Dasar uji McNemar untuk perbandingan dua classifier pada Tahap 5/10.)*
13. **Hall-Beyer, M.** (2017). Practical guidelines for choosing GLCM textures to use in landscape classification tasks over a range of moderate spatial scales. *International Journal of Remote Sensing*, 38(5), 1312–1338. https://doi.org/10.1080/01431161.2016.1278314 *(Pemilihan band, kuantisasi, dan fitur tekstur GLCM Tahap 5.)*
14. **Haralick, R. M., Shanmugam, K., & Dinstein, I.** (1973). Textural features for image classification. *IEEE Transactions on Systems, Man, and Cybernetics*, SMC-3(6), 610–621. https://doi.org/10.1109/TSMC.1973.4309314 *(Formulasi matematis fitur tekstur GLCM.)*
15. **Malczewski, J., & Rinner, C.** (2015). *Multicriteria Decision Analysis in Geographic Information Science*. Berlin/Heidelberg: Springer. https://doi.org/10.1007/978-3-540-74757-4 *(Kerangka GIS-MCDA, reklasifikasi, dan analisis sensitivitas bobot Tahap 6–8.)*
16. **McFeeters, S. K.** (1996). The use of the Normalized Difference Water Index (NDWI) in the delineation of open water features. *International Journal of Remote Sensing*, 17(7), 1425–1432. https://doi.org/10.1080/01431169608948714 *(Rumus NDWI Tahap 5.)*
17. **Roberts, D. R., Bahn, V., Ciuti, S., Boyce, M. S., Elith, J., Guillera-Arroita, G., ... & Dormann, C. F.** (2017). Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. *Ecography*, 40(8), 913–929. https://doi.org/10.1111/ecog.02881 *(Dasar Spatial Block Cross-Validation untuk mencegah kebocoran spasial.)*
18. **Rouse, J. W., Haas, R. H., Schell, J. A., & Deering, D. W.** (1974). Monitoring vegetation systems in the Great Plains with ERTS. *NASA Special Publication*, 351, 309–317. *(Rumus NDVI Tahap 5.)*
19. **Saaty, T. L.** (1980). *The Analytic Hierarchy Process: Planning, Priority Setting, Resource Allocation*. New York: McGraw-Hill. *(Teori AHP, matriks resiprokal, eigenvektor, CI, RI, dan CR Tahap 4 & 7.)*
20. **Shaheen, S., Cohen, A., & Zohdy, I.** (2016). *Shared Mobility: Current Practices and Guiding Principles* (Report No. FHWA-HOP-16-022). U.S. Department of Transportation, Federal Highway Administration. *(Konteks mobilitas bersama & titik jemput transportasi daring.)*
21. **Shannon, C. E.** (1948). A mathematical theory of communication. *Bell System Technical Journal*, 27(3), 379–423. https://doi.org/10.1002/j.1538-7305.1948.tb01338.x *(Dasar entropi informasi untuk pembobotan objektif Shannon Entropy Tahap 7.)*
22. **Transportation Research Board (TRB)** (2014). *Access Management Manual* (2nd ed.). Washington, DC: National Academies of Sciences, Engineering, and Medicine. *(Dasar hierarki akses koridor C3 & area fungsional persimpangan C5.)*
23. **Wang, M., & Mu, L.** (2018). Spatial disparities of Uber accessibility: An exploratory analysis in Atlanta, USA. *Computers, Environment and Urban Systems*, 67, 169–175. https://doi.org/10.1016/j.compenvurbsys.2017.09.003 *(Hubungan kepadatan penduduk & aksesibilitas layanan ride-hailing untuk C2.)*
24. **Zha, Y., Gao, J., & Ni, S.** (2003). Use of normalized difference built-up index in automatically mapping urban areas from TM imagery. *International Journal of Remote Sensing*, 24(3), 583–594. https://doi.org/10.1080/01431160304987 *(Rumus NDBI berbasis SWIR1–NIR Tahap 5.)*
25. **Moran, P. A. P.** (1950). Notes on continuous stochastic phenomena. *Biometrika*, 37(1/2), 17–23. https://doi.org/10.1093/biomet/37.1-2.17 *(Formulasi Global Moran's I Tahap 9.)*
26. **Cliff, A. D., & Ord, J. K.** (1981). *Spatial Processes: Models & Applications*. London: Pion. *(Variansi analitis randomization & normality Global Moran's I Tahap 9.)*
27. **Anselin, L.** (1995). Local Indicators of Spatial Association—LISA. *Geographical Analysis*, 27(2), 93–115. https://doi.org/10.1111/j.1538-4632.1995.tb00338.x *(Local Moran's I, conditional permutation, dan klasifikasi kuadran HH/LL/HL/LH Tahap 9.)*
28. **Benjamini, Y., & Hochberg, Y.** (1995). Controlling the false discovery rate: A practical and powerful approach to multiple testing. *Journal of the Royal Statistical Society: Series B (Methodological)*, 57(1), 289–300. https://doi.org/10.1111/j.2517-6161.1995.tb02031.x *(Koreksi pengujian berganda FDR pada 87.421 sel LISA Tahap 9.)*
29. **Cohen, J.** (1960). A coefficient of agreement for nominal scales. *Educational and Psychological Measurement*, 20(1), 37–46. https://doi.org/10.1177/001316446002000104 *(Cohen's Kappa pada Confusion Matrix Tahap 10.)*
30. **Cohen, J.** (1968). Weighted kappa: Nominal scale agreement provision for scaled disagreement or partial credit. *Psychological Bulletin*, 70(4), 213–220. https://doi.org/10.1037/h0026256 *(Quadratic Weighted Kappa tambahan untuk evaluasi ordinal WP Tahap 10.)*
31. **McNemar, Q.** (1947). Note on the sampling error of the difference between correlated proportions or percentages. *Psychometrika*, 12(2), 153–157. https://doi.org/10.1007/BF02295996 *(Uji McNemar berpasangan RF vs SVM dan WP-AHP vs WP-Entropy Tahap 10.)*

---

## 3. Sumber dataset resmi

- **BIG (Badan Informasi Geospasial)** (2026). Batas Administrasi Kecamatan dan Kelurahan Kecamatan Klojen, Kota Malang (EPSG:32749).
- **BPS Kota Malang & Disdukcapil Kota Malang** (2026). *Kecamatan Klojen Dalam Angka 2026* (data kependudukan Semester I 2025).
- **Copernicus Sentinel-2B MSI Level-2A** (2026). Scene `S2B_T49MFM_20261011T024748_L2A` (11 Oktober 2026) via Earth Search STAC AWS (`sentinel-2-c1-l2a`). *Contains modified Copernicus Sentinel data 2026.*
- **OpenStreetMap Contributors** (2026). Jaringan Jalan, Simpul Persimpangan, dan POI Kecamatan Klojen (lisensi ODbL).
- **Zanaga, D., et al.** (2022). *ESA WorldCover 10 m 2021 v200* (Tile `S09E111`, CC-BY 4.0). Zenodo. https://doi.org/10.5281/zenodo.7254221.

---

## 4. Dokumentasi perangkat lunak (bukan pengganti referensi ilmiah)

- PostgreSQL 17.12 & PostGIS 3.7.0 Documentation; QGIS 3.44 LTR Documentation; GeoPandas, Rasterio, NumPy, SciPy, scikit-learn, scikit-image, dan PySAL Documentation.

---

## 5. Matriks adaptasi terhadap artikel acuan dosen

| Artikel Acuan | Yang Diadaptasi | Yang Diubah pada Penelitian Ini |
|---|---|---|
| **[A1]** Bachriwindi et al. (2019) | Perhitungan vektor $S$ dan $V$ Weighted Product. | Objek diubah dari kerusakan pascabencana ke kesesuaian titik jemput transportasi daring; diterapkan per sel raster 10 m (`87.421` alternatif) dengan perbandingan bobot AHP vs Shannon Entropy dan sensitivitas OAT ±20%. |
| **[A2]** Almais et al. (2023) | Pengelompokan berbasis PCA pada indikator agregat wilayah. | Indikator diubah menjadi profil kesesuaian & infrastruktur 11 kelurahan Klojen (disiapkan di Tahap 8 untuk PCA & perbandingan LISA di Tahap 9). |
| **[A3]** Almais et al. (2023) | Alur pengumpulan penilaian surveyor lapangan berbasis formulir digital terstruktur. | Diimplementasikan pada KoboToolbox dengan bukti foto kertas tulisan tangan NIM/tanggal dan audit validasi multidimensi 8 dimensi (Tahap 4 & 4.1). |
| **[A5]** Almais et al. (2024) | Ekstraksi fitur tekstur citra berbasis GLCM. | Diterapkan pada citra satelit multispektral Sentinel-2B 10 m (`moving window 5×5` pada B08) untuk klasifikasi tutupan lahan urban (C4) dengan perbandingan RF vs SVM. |
| **[A6]** Almais et al. (2025) | Evaluasi performa model klasifikasi menggunakan *confusion matrix*. | Dilengkapi Overall Accuracy, Cohen's Kappa, *Producer's/User's Accuracy*, dan uji McNemar (asimtotik + *exact binomial*) pada titik survei lapangan independen (disiapkan untuk Tahap 10). |
