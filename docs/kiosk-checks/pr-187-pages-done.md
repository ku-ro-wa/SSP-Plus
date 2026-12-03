# Kiosk check: PR #187, pages done on the thank-you screen (issue #186)

While a job prints, the thank-you screen shows how many of its pages are done, from the
printer's own page count. It reads it every few seconds, so the screen can be up to about 3 s
behind the paper.

**Time:** about 15 minutes. **Paper:** about 15 sheets. **Cash:** about ₱60.
**Files:** `C-bw-5-pages.pdf` and `F-color-10-pages.pdf` on a USB drive.

## 1. Run the PR branch

```bash
cd ~/SSP-Plus
git log --oneline -1                  # write down the commit
systemctl --user stop ssp-kiosk
git fetch origin feature/print-page-progress
git switch --detach origin/feature/print-page-progress
systemctl --user start ssp-kiosk
```

## 2. One file

Print `F-color-10-pages.pdf`, Color, 1 copy.

- [ ] Shortly after paying, the screen shows `Printing: 0 of 10 pages done`.
- [ ] The count goes up as sheets come out, at most a few seconds behind.
- [ ] It ends with `Kindly collect your documents...` as before.

## 3. Several files

Tick `C-bw-5-pages.pdf` and `F-color-10-pages.pdf` (B&W is fine), 1 copy each.

- [ ] The screen shows `Printing file 1 of 2 · N of 15 pages done`, then `file 2 of 2`, with N
      going up across both files (it doesn't restart at 0 for the second file).

## 4. Put it back

```bash
systemctl --user stop ssp-kiosk
git switch --detach <the commit from step 1>    # or: git switch main
systemctl --user start ssp-kiosk
```

## Results (copy into the PR)

| Check | Result |
|---|---|
| 2. One file: starts at 0 of 10, counts up, ends normally | |
| 2. How far behind the paper (roughly) | |
| 3. Several files: file and page counts | |
