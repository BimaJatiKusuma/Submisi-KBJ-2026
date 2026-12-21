#!/bin/bash
set -e

# Add BasicTeX / TeX Live to PATH
export PATH="/Library/TeX/texbin:$PATH"

# Move to paper directory
cd "$(dirname "$0")"

echo "==> Step 1/4: pdflatex (Pass 1)"
pdflatex -interaction=nonstopmode main.tex > /dev/null

echo "==> Step 2/4: bibtex"
bibtex main

echo "==> Step 3/4: pdflatex (Pass 2)"
pdflatex -interaction=nonstopmode main.tex > /dev/null

echo "==> Step 4/4: pdflatex (Pass 3 - Final Cross-references)"
pdflatex -interaction=nonstopmode main.tex > /dev/null

echo "=========================================================="
echo "SUCCESS: main.pdf generated successfully ($(du -h main.pdf | cut -f1))"
echo "=========================================================="

