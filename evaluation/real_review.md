# Public repository review protocol

The 126 synthetic cases are the development and regression suite. The [public repository manifest](real_repositories.json) pins 15 Python source files across five public MIT-licensed repositories as an evaluation set. The scan root for each sample is its recorded scope, with the selected file paths preserved. Review these samples as static source.

The [labels](real_labels.json) were recorded from source before scoring. A label refers to a rule and an exact location. A **positive** is a review candidate whose source pattern warrants a warning. A **negative** is a reviewed control where the rule should stay quiet. An **unsupported** label records a framework, layout, or data flow for which the scanner lacks coverage. Keep these separate from the confusion matrix.

Count a finding only when its rule, path, and location match a labelled instance. Report findings outside those labels as unadjudicated. Record partial scans and their diagnostics even when the scanner produces no findings. Report timings for the scan alone. This is a purposive sample of example code. The small number of positives limits any inference about precision or recall elsewhere.
