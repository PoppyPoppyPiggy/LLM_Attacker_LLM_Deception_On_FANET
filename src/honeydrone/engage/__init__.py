"""Engage — MITRE Engage stage judgement + Reassure/Motivate/Direct/Disrupt (R3).

Modules:
- ``stage``      attack-stage classifier from the attacker-visible event stream (Expose;
                 ground-truth-independent, transitions carry real event_ids)
- ``approaches`` stage -> Reassure/Motivate (Elicit) / Direct/Disrupt (Affect)
- ``rag``        5-corpus retrieval; RUNTIME loads only Expose/Affect/Elicit, never the
                 offline Prepare/Understand (ground truth)

Persona / Pocket Litter / Breadcrumb / Decoy assets (R4) and the Evaluator (R5) are NOT
here — R3 only prepares the offline Prepare/Understand corpora as data.
"""
