"""ATS-optimized LaTeX resume templates."""

from pathlib import Path

GULF_TEMPLATE = "gulf"

# 2-Page Keyword-Dense Executive Tech Template (Modeled after Muhammad Sarim's design)
# NOTE: Uses only standard pdflatex packages — no fontspec, no fontconfig dependency.
SARIM_2PAGE_TEMPLATE = r"""\documentclass[a4paper,11pt]{article}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{helvet}
\renewcommand{\familydefault}{\sfdefault}
\usepackage{titlesec}
\usepackage{xcolor}
\usepackage{enumitem}
\usepackage[hidelinks]{hyperref}
\usepackage{tabularx}
\usepackage{geometry}
\usepackage{needspace}

\geometry{
  top=0.6in,
  bottom=0.6in,
  left=0.68in,
  right=0.68in
}

\definecolor{accent}{HTML}{1A5276}
\definecolor{accentlight}{HTML}{2980B9}
\definecolor{headline}{HTML}{111827}
\definecolor{subtext}{HTML}{4B5563}
\definecolor{bodytext}{HTML}{1F2937}
\definecolor{rulecolor}{HTML}{D5D8DC}

\titleformat{\section}
  {\color{headline}\bfseries\large}
  {}{0em}{}
  [\vspace{2pt}{\color{rulecolor}\titlerule[0.5pt]}]
\titlespacing*{\section}{0pt}{9pt}{5pt}

\setlist[itemize]{leftmargin=1.1em,label=\textbullet,itemsep=2pt,topsep=3pt,parsep=0pt}

\newcommand{\experienceHeader}[3]{
  \Needspace{5\baselineskip}
  \par\addvspace{6pt}\noindent
  {\bfseries #1}\if\relax\detokenize{#2}\relax\else\enspace\textbar\enspace #2\fi\par
  {\small\color{subtext} #3}\par
}

\newcommand{\techStackRow}[1]{
  \noindent{\small\textbf{Technologies:} #1}\par
}

\urlstyle{same}
\raggedbottom
\raggedright
\setlength{\parindent}{0pt}
\pagestyle{empty}

\begin{document}

{\fontsize{25}{28}\selectfont\bfseries\color{headline} <<FULL_NAME>>}\par
\vspace{3pt}
{\large\bfseries\color{accent} <<CV_HEADLINE>>}\par
\vspace{4pt}
{\small\color{subtext} <<CONTACT_LINE>>}\par

<<SUMMARY_SECTION>>

<<SKILLS_SECTION>>

<<EXPERIENCE_SECTION>>

<<PROJECTS_SECTION>>

<<EDUCATION_SECTION>>

<<CERTIFICATIONS_SECTION>>

\end{document}
"""

# Jake's Resume style - 1-page, high density, 100% ATS-parseable
JAKE_ATS_TEMPLATE = r"""\documentclass[letterpaper,10pt]{article}

\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{latexsym}
\usepackage[empty]{fullpage}
\usepackage{titlesec}
\usepackage[usenames,dvipsnames]{color}
\usepackage{verbatim}
\usepackage{enumitem}
\usepackage[hidelinks]{hyperref}
\usepackage{fancyhdr}
\usepackage[english]{babel}
\usepackage{tabularx}

\pagestyle{fancy}
\fancyhf{}
\fancyfoot{}
\renewcommand{\headrulewidth}{0pt}
\renewcommand{\footrulewidth}{0pt}

% Adjust margins
\addtolength{\oddsidemargin}{-0.5in}
\addtolength{\evensidemargin}{-0.5in}
\addtolength{\textwidth}{1in}
\addtolength{\topmargin}{-.5in}
\addtolength{\textheight}{1.0in}

\urlstyle{same}
\raggedbottom
\raggedright
\setlength{\tabcolsep}{0in}

% Sections formatting
\titleformat{\section}{
  \vspace{-4pt}\scshape\raggedright\large
}{}{0em}{}[\color{black}\titlerule \vspace{-5pt}]

% Custom commands
\newcommand{\resumeItem}[1]{
  \item\small{
    {#1 \vspace{-2pt}}
  }
}

\newcommand{\resumeSubheading}[4]{
  \vspace{-2pt}\item
    \begin{tabular*}{0.97\textwidth}[t]{l@{\extracolsep{\fill}}r}
      \textbf{#1} & #2 \\
      \textit{\small#3} & \textit{\small #4} \\
    \end{tabular*}\vspace{-7pt}
}

\newcommand{\resumeProjectHeading}[2]{
    \item
    \begin{tabular*}{0.97\textwidth}{l@{\extracolsep{\fill}}r}
      \small#1 & #2 \\
    \end{tabular*}\vspace{-7pt}
}

\newcommand{\resumeSubItem}[1]{\resumeItem{#1}\vspace{-4pt}}
\renewcommand\labelitemii{$\vcenter{\hbox{\tiny$\bullet$}}$}

\newcommand{\resumeSubHeadingListStart}{\begin{itemize}[leftmargin=0.15in, label={}]}
\newcommand{\resumeSubHeadingListEnd}{\end{itemize}}
\newcommand{\resumeItemListStart}{\begin{itemize}}
\newcommand{\resumeItemListEnd}{\end{itemize}\vspace{-5pt}}

\begin{document}

% ---------- HEADING ----------
\begin{center}
    \textbf{\Huge \scshape <<FULL_NAME>>} \\ \vspace{2pt}
    \small <<PHONE>> $|$ \href{mailto:<<EMAIL>>}{\underline{<<EMAIL>>}} $|$ 
    \href{<<LINKEDIN_URL>>}{\underline{LinkedIn}} $|$
    \href{<<PORTFOLIO_URL>>}{\underline{Portfolio}} $|$
    <<LOCATION>>
\end{center}

<<SUMMARY_SECTION>>

<<SKILLS_SECTION>>

<<EXPERIENCE_SECTION>>

<<PROJECTS_SECTION>>

<<EDUCATION_SECTION>>

<<CERTIFICATIONS_SECTION>>

\end{document}
"""

TEMPLATES = {
    GULF_TEMPLATE: {
        "name": "GULF",
        "description": "Original-style A4 CV with orange headings, profile photo, and job-specific content for Gulf roles.",
        "template": (Path(__file__).parent / "templates" / "GULF.tex").read_text(encoding="utf-8"),
    },
    "sarim_2page": {
        "name": "Modern 2-Page Executive Tech (Keyword-Dense - Recommended)",
        "description": "Max 2 pages with elegant accent headers, dedicated Technologies row per role, and rich ATS keywords.",
        "template": SARIM_2PAGE_TEMPLATE,
    },
    "jake_ats": {
        "name": "Jake's ATS 1-Page Minimalist",
        "description": "Compact single-page tech standard with high-density monochrome layout.",
        "template": JAKE_ATS_TEMPLATE,
    },
}
