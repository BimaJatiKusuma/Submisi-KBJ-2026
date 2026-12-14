# Author

- Nama: Vladimir Ivan Koroh
- NRP: 6025261015
- Institution: Institut Teknologi Sepuluh Nopember
- Course: Komputasi Berbasis Jaringan

# Addressing Novel Attacks within the NRASecure Model: Novelty-Triggered Sample Selection for Limited-Label Adaptation

## Abstract

NRASecure is a compact intrusion detector (25,345 parameters in our runs) for 5G-enabled smart
grids that pairs canonical correlation analysis (CCA) with a Jaspen correlative convolutional neural
network (CNN). Its published results were based on random 80:20 splits, which may not reveal how it
behaves when attack signals are absent during training. Based on the experiments, the NRASecure model
was trained on 80,000 KDDTrain+ subset rows; it reaches 97.9% recall on a held-out internal split
(20.000 subset rows from KDDTrain+) but only 61.2% on KDDTest+ and 48.6% on KDDTest-21. The
loss is concentrated on absent attack types (recall 23.5%) or those rarely included in the training data
(12.2%), while recall for common types remains at 97.8%. At a matched 5% false-positive rate, the 1-NN
distance achieves a detection rate up to 30.2 percentage points higher than the model score.  
The experiment extracts 1,000 labeled samples from an adaptation pool either using the distance
trigger or at random; the model is then fine-tuned entirely on a random replay of 10,000 old training rows.
Across ten seeds, when the pool and hold-out share attack types, trigger-selected samples raise the
detection rate for novel types by 24.7 percentage points (pp) versus 15.9 pp for random selection
(difference 8.7 pp, 95% CI 6.4 to 11.0). When the hold-out contains only attack types never labeled, the
gain is smaller and less stable: +8.1 pp for the trigger (CI 2.1 to 14.0) and +4.0 pp for random selection
(CI −1.2 to 8.6) across eight fixed-type partitions. The trigger's advantage over random selection there
(+4.1 pp, CI 1.3 to 7.4) is not firmly established (uncorrected Wilcoxon p = 0.039, lower CI bound near
zero). Gains concentrate in a few attack types, and some types degrade. Updating only the decision layer
changes nothing, and two further variants (reference-set update and latent-space novelty) did not
outperform the main approach.

## Keywords

network intrusion detection; novel attacks; novelty detection; limited-label adaptation; replay;
NSL-KDD; smart grid

## Repository Structure

Submisi-KBJ-2026/
│
├── paper/
│ └── Handling Novel Attacks in NRASecure Novelty-Triggered Sample Selection for Limit.pdf
│ └── Handling Novel Attacks in NRASecure Novelty-Triggered Sample Selection for Limit.docx
│ └── KBJ_References.bib
│
├── src/
│ ├── baseline/
│ ├── novelty_detection/
│ └── adaptation/
│
├── results/
│ ├── baseline/
│ ├── novelty_detection/
│ └── adaptation/
│
├── datasets.md
├── requirements.txt
├── environment-freeze.txt
├── THIRD_PARTY_NOTICES.md
├── LICENSE
└── README.md

## Environtment

- Python: 3.11
- TensorFlow: 2.21
- Keras: 3
- scikit-learn
- SciPy
- pandas
- NumPy

Exact package versions are provided in requirements.txt
and environment-freeze.txt.

## Reproducibility

This research builds upon the NRASecure framework described in the following publication:

**NRASecure: A deep learning-based framework for enhancing security in 5G-enabled smart grid networks.**

_Results in Engineering_, 2026.

https://doi.org/10.1016/j.rineng.2026.111290

The original publication serves as the primary methodological reference for reproducing the NRASecure baseline, including its feature selection approach and detection framework.

This repository provides the implementation and experimental extensions developed in this study, including:

- Baseline implementation and evaluation.
- Novelty detection and threshold calibration.
- Novelty-triggered sample selection.
- Limited-label model adaptation.
- Replay-based adaptation experiments.
- Evaluation across novel, rare, and common attack groups.

To reproduce the experiments, users should:

1. Refer to the original NRASecure publication for the baseline methodology.
2. Obtain the required NSL-KDD dataset.
3. Install the dependencies listed in `requirements.txt`.
4. Follow the implementation and experimental configurations provided in this repository.
5. Use the documented random seeds and evaluation procedures.

The repository's experimental scripts, configurations, and result files provide additional details required to reproduce the extensions introduced in this study.

Reproduction of the original NRASecure results may require access to additional experimental details or data from the original authors.

## License

This work is licensed under the
[Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International License](https://creativecommons.org/licenses/by-nc-nd/4.0/).

[![CC BY-NC-ND 4.0](https://licensebuttons.net/l/by-nc-nd/4.0/88x31.png)](https://creativecommons.org/licenses/by-nc-nd/4.0/)
