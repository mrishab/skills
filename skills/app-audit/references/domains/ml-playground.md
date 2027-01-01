# Domain Pack: ML Playgrounds & Interactive Model Explorers

Load this pack alongside the core `app-audit` workflow when auditing a client-side machine learning playground, educational data science tool, or interactive model explorer.

---

## 1. Extra Domain Personas

Run these 3 personas in addition to the 7 core personas in [subagent_roles.md](../subagent_roles.md):

### Domain Agent A: ML Student & Learning Experience Researcher
- **Mindset**: Undergraduate enrolled in an intro ML course; knows concepts (overfitting, decision boundaries, gradient descent, hyperparameters) and relies on visuals to build intuition.
- **Scope**:
  - Does the app teach accurate intuition or reinforce misconceptions?
  - Are tooltips, formula popovers, and textual summaries pedagogically sound?
  - When changing hyperparameters (learning rate, polynomial degree, regularization `lambda`), does the visual clearly show *why* and *how* the outcome shifts?
  - Does it explain *why* a model failed to converge or overfit?

### Domain Agent B: Experienced ML Practitioner & Data Scientist
- **Mindset**: Senior ML engineer/data scientist with zero tolerance for statistical or algorithmic inaccuracies.
- **Scope**:
  - Are algorithms faithful to standard formulations (e.g., SVM dual, regularization penalty, distance metric)?
  - Are train/test splits leak-free and stratified when imbalanced?
  - Are metrics (precision, recall, F1, log-loss, MSE, R², ROC-AUC) computed on the stated subset?
  - Are convergence diagnostics, iteration counts, loss curves, and weights exposed where needed?

### Domain Agent C: Visualization & Data Integrity Specialist
- **Mindset**: Scientific plotting and visual analytics expert.
- **Scope**:
  - **Aspect Ratio**: Are 2D feature plots rendered with 1:1 isotropic aspect ratios so Euclidean distance is undistorted (critical for KNN, K-Means, SVM)?
  - **Decision Boundary Fidelity**: Is contour/grid resolution fine enough, free of staircasing, pixel shifts, or inverted class colors?
  - **Color Semantics**: Are class colors unambiguous and colorblind-accessible?
  - **Axes & Legends**: Are axes labeled with feature names/units and legends synchronized with active classes?
  - **Dynamic Updates**: Do animations (gradient descent path, moving centroids) render cleanly without tearing?

---

## 2. ML-Specific End-to-End Journeys & Adversarial Inputs

### Representative Journeys
1. "Investigate how polynomial degree leads to overfitting on noisy sinusoidal data."
2. "Compare Linear SVM vs. RBF Kernel SVM on a non-linearly separable XOR dataset."
3. "Demonstrate K-Means failure modes on non-convex or concentric ring clusters."
4. Switch models (e.g., Logistic Regression -> SVM -> Decision Tree) and confirm dataset and config persistence.

### Adversarial Inputs
- **Extreme hyperparameters**: learning rate `0`, `1e-6`, `1e3`; regularization `0`, negative (if allowed), huge; clusters `K = 1`, `K = N`, `K > N`; polynomial degree `0`, `1`, `50`.
- **Degenerate datasets**: 0 points, 1 point per class, identical `(x, y)` coordinates with conflicting labels, perfectly collinear points, heavily imbalanced classes.
- **Error recovery**: Non-convergence or singular matrices fail gracefully with actionable feedback rather than hanging the browser tab.

---

## 3. ML-Specific Severity Examples

- **P0**: App hangs indefinitely during training; binary cross-entropy loss is negative; decision boundary completely inverted.
- **P1**: Training score shown under "Validation/Test Score" label; KNN distance distorted by stretched axes; stale metrics/boundary shown after hyperparameter change.
- **P2**: No loading indicator during long training; confusion matrix missing axis labels; switching algorithms wipes custom drawn points without warning.
- **P3**: Minor decimal rounding inconsistency; low contrast on inactive slider.
- **P4**: Side-by-side model comparison; drag-and-drop data points; shareable experiment URL.

---

## 4. Mathematical & Statistical Verification Proofs

### Classification Metrics

Given a binary confusion matrix (`TP`, `FN`, `FP`, `TN`):

- `Accuracy = (TP + TN) / (TP + TN + FP + FN)`
- `Precision = TP / (TP + FP)` (guard against `TP + FP = 0`)
- `Recall = TP / (TP + FN)`
- `F1 = 2 * Precision * Recall / (Precision + Recall) = 2 * TP / (2 * TP + FP + FN)`
- `Log Loss = -(1/N) * sum(y_i * log(p_i) + (1 - y_i) * log(1 - p_i))` *(clip `p_i` to `[eps, 1 - eps]`, e.g. `eps = 1e-15`, to avoid `log(0)` producing `NaN`/`Infinity`)*

**Minimal Test Case (8 samples, threshold `0.50`, asymmetric so all 4 metrics differ)**:
- `Y = [1, 1, 1, 0, 0, 0, 0, 0]`
- `P_hat = [0.90, 0.80, 0.40, 0.70, 0.60, 0.30, 0.20, 0.10]` -> `Y_hat = [1, 1, 0, 1, 1, 0, 0, 0]`
- Expected: `TP = 2, FN = 1, FP = 2, TN = 3` -> `Accuracy = 5/8 = 0.6250`, `Precision = 2/4 = 0.5000`, `Recall = 2/3 ≈ 0.6667`, `F1 = 4/7 ≈ 0.5714`.

**Common failure modes**: displaying train score as validation/test score; `F1` showing `NaN` when `TP + FP = 0`; swapping positive/negative class convention between precision and recall.

### Regression Metrics

- `MSE = (1/N) * sum((y_i - y_hat_i)^2)`
- `RMSE = sqrt(MSE)`
- `MAE = (1/N) * sum(|y_i - y_hat_i|)`
- `R^2 = 1 - SS_res / SS_tot = 1 - sum((y_i - y_hat_i)^2) / sum((y_i - y_bar)^2)`

*Note: `R^2` can be negative when predictions are worse than the mean baseline `y_bar`. Clamping `R^2` at `0` masks poor fit.*

**Minimal Test Case (4 samples)**:
- `y = [2.0, 4.0, 5.0, 9.0]` (`y_bar = 5.0`), `y_hat = [2.5, 3.5, 6.0, 8.0]`
- Errors: `e = [-0.5, 0.5, -1.0, 1.0]`, `sum(e^2) = 2.50`, `sum(|e|) = 3.00`, `SS_tot = 9 + 1 + 0 + 16 = 26.0`
- Expected: `MSE = 0.625`, `RMSE = sqrt(0.625) ≈ 0.7906`, `MAE = 0.75`, `R^2 = 1 - 2.5/26.0 ≈ 0.9038`.

### Clustering (K-Means Inertia / WCSS)

- `WCSS = sum_k sum_{x in C_k} ||x - mu_k||^2`
- For `K = 1`, `WCSS = N * sum_d Var_pop(x_d)` (sum of per-feature population variances times `N`).
- For `K = N` (distinct points with distinct initial centroids, e.g., k-means++), `WCSS = 0`. Any non-zero value is defective.

### Geometric & Decision-Boundary Integrity

1. **Aspect Ratio / Distance Distortion**: Place 3 equidistant points forming an equilateral triangle. If the rendered cluster or decision boundary is asymmetric, screen pixels are unscaled relative to data coordinates.
2. **Decision Boundary Mesh**: Check for low-resolution staircasing, off-by-one pixel offsets between points and contours, and inverted class region colors.

### ML-Specific State Staleness Check

Extend the core State Staleness Protocol in [verification_guide.md](../verification_guide.md):

1. Train on Dataset A with parameter `P = 1.0`; record displayed accuracy and boundary fit.
2. Change `P = 5.0` *without* clicking Train/Run; confirm auto-recompute or an explicit stale/retrain banner.
3. Click canvas to add 5 new points; confirm boundary/metrics reset, recompute, or flag data changes.
