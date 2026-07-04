# Domain Model  [Scientific Investigation Process Flow](https://app.eraser.io/workspace/Rnv6GIDEL8yvdJOgeMpH?diagram=y0LhngFdVLHIfSPdyL3I)

The platform is centered around one primary business object: **Investigation**.

An Investigation represents the complete decision process created from a business question. Rather than storing only the final answer, it captures the full investigation, including hypotheses, evidence, conclusions and alternative investigation branches.

---

## Core Aggregate Root

### Investigation
**Investigation** is the primary aggregate root of the platform.

It owns:

- investigation question;
- hypotheses;
- evidence relationships;
- conclusions;
- investigation branches.

Investigation is the source of truth.

All user-facing views — including Investigation Report, Investigation Timeline, Decision Graph and Evidence Explorer — are derived from the Investigation.

---

## Core Domain Entities

### Investigation Question
Defines the business objective of an investigation.

It specifies:

- original business question;
- investigation scope;
- assumptions;
- constraints.

Example:
> Show the evolution of AI risks in annual reports.

---

### Hypothesis
Represents a possible explanation evaluated during an investigation.

A hypothesis is supported or challenged through evidence before contributing to a conclusion.

Example:
> AI regulation risk became significantly more important after 2022.

---

### Evidence
Represents a specific piece of information considered during an investigation.

Evidence is not the same as a document.

A document is the source. Evidence is the relevant information extracted from that source.

Evidence may:

- support a hypothesis;
- contradict a hypothesis;
- be rejected as irrelevant.

---

### Evidence Source
Represents the origin of evidence.

Examples include:

- annual reports;
- internal documentation;
- source code repositories;
- log files;
- legal documents;
- incident reports.

Evidence Source answers:
> Where did this information come from?

---

### Conclusion
Represents the outcome of an investigation.

Every conclusion must remain traceable to the evidence that supports it.

A conclusion without traceable evidence is not considered valid.

---

### Investigation Branch
Represents an alternative investigation created from a user challenge.

A branch preserves the original investigation while allowing a different line of reasoning to evolve independently.

Examples include:

- including previously rejected evidence;
- changing investigation assumptions;
- evaluating an alternative hypothesis;
- comparing another industry or time period.

Multiple investigation branches can be compared side by side without modifying the original investigation.

---

## Domain Relationships

[Scientific Investigation Process Flow](https://app.eraser.io/workspace/Rnv6GIDEL8yvdJOgeMpH?diagram=y0LhngFdVLHIfSPdyL3I)
