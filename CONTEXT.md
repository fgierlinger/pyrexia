# PyRexia

The health log of one household: who had a fever, who was given which medicine,
and who was sick when.

## Language

**Household**:
The group of people whose health is logged together. One installation serves exactly one household.
_Avoid_: Family, tenant

**Person**:
A member of the household whose health is logged.
_Avoid_: Patient, user

**Reading**:
One temperature measurement of a person at a point in time.
_Avoid_: Fever, measurement

**Medicine**:
A product as it is named on the package, such as Nurofen syrup.
_Avoid_: Drug, medication

**Active ingredient**:
The substance that makes a medicine work, such as ibuprofen. Different medicines can share one.
_Avoid_: Agent, compound

**Dose**:
One medicine given to one person at a point in time.
_Avoid_: Medication, intake

**Given by**:
The user who gave a dose to a person. It can differ from the user who logged it.

**Note**:
A free-text observation about a person at a point in time, such as "vomited twice".
_Avoid_: Comment, symptom

**Diagnosis**:
A named condition logged for a person on one date, such as an ear infection. It has no duration and does not affect sick days.
_Avoid_: Illness, disease

**Subfebrile**:
A raised temperature that is not yet a fever.
_Avoid_: Mild fever

**Febrile**:
A temperature high enough to count as a fever.
_Avoid_: High temperature

**Sick day**:
A calendar day on which a person has at least one subfebrile or febrile reading. Doses, notes and diagnoses never make a sick day.
_Avoid_: Fever day, illness day

**Episode**:
A run of a person's sick days with at most two days without one between them. Always calculated, never entered.
_Avoid_: Illness, sickness period

**User**:
Someone who can log in and log entries. A user is not necessarily a person whose health is logged, or the reverse.
_Avoid_: Account, person
