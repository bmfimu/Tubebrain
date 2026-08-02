# EEL2 in TubeBrain

## Operational purpose

EEL2 is TubeBrain's operational relational-state measurement framework. It converts real completed provider-call measurements into a signed, directed mathematical field.

The raw counters are sensors. EEL2 is the organization constructed from their movement.

## What EEL2 can describe

- normalized operational activation;
- change relative to the installation's learned baseline;
- surrounding system movement;
- directed relations among active channels;
- directional sign organization;
- change between complete relational fields;
- stable, moving, or reorganizing patterns;
- repeated or mixed movement trends.

## What EEL2 does not prove

- answer correctness;
- objective intelligence;
- physical energy in joules or watts;
- biological feeling;
- emotion;
- consciousness;
- sentience;
- physical causation.

TubeBrain may describe “how the brain appears to feel operationally,” meaning its functional measured operating experience.

## One-operation delay

A provider cannot receive measurements that do not exist until its response ends.

```text
completed run n-1 EEL2 summary
→ provider run n
→ run n measurements
→ EEL2 state n
→ available to later analysis/run n+1
```

## Observed vector

At completed operation time `t_k`:

```text
Q(t_k) = [Q_1(t_k), ..., Q_N(t_k)]
```

Current TubeBrain channels include cumulative and latest measurements such as:

- prompt tokens;
- completion tokens;
- total tokens;
- active API seconds;
- known provider cost;
- input/output characters;
- successes/errors/truncations/completed outputs;
- latest end-to-end response time;
- latest completion status;
- total-token processing rate;
- completion-token rate;
- output-token-cap fraction;
- prompt-token fraction;
- output/input character ratio.

## Raw rate

```text
r_i(t_k) = [Q_i(t_k) - Q_i(t_(k-1))] / [t_k - t_(k-1)]
```

TubeBrain's time axis is explicitly labeled `cumulative_active_api_seconds`.

## Frozen robust scale

Each channel gets a positive reference scale `s_i` after warmup:

1. `1.4826 × baseline rate MAD`
2. baseline median absolute rate
3. `1.4826 × available-history rate MAD`
4. available-history median absolute rate
5. available-history RMS
6. unit fallback for an effectively constant channel

Scales are frozen so later states remain comparable.

## Signed normalized activation

```text
rho_i = r_i / s_i
```

- positive `rho`: increasing channel rate;
- negative `rho`: decreasing channel rate;
- larger absolute `rho`: stronger movement relative to reference.

## Relative change and surrounding field

```text
p_i = [Q_i(current) - Q_i(previous)] / max(|Q_i(current)|, |Q_i(previous)|, 1)
P_i = sum over j != i of p_j
```

`P_i` describes how the rest of the measured system moved around channel `i`.

## Signed forward field

Parameters:

```text
alpha = 1.05
beta  = 0.97
gamma = 0.00311
```

Signed power:

```text
x^(<alpha>) = sign(x) × |x|^alpha
```

Forward field:

```text
E_i* = gamma × sign(rho_i) × |rho_i|^alpha × exp(beta × P_i)
```

For nonzero `rho_i`:

```text
ln|E_i*| = ln(gamma) + alpha ln|rho_i| + beta P_i
```

When `rho_i = 0`, the signed forward value is zero and the logarithmic magnitude is unavailable, not fake zero.

## Directed inverse relational field

For ordered pair `i -> j`:

```text
H_ij = [ln(|rho_j|/gamma) - alpha ln|rho_i|] / beta
```

Only when both rates are nonzero and `i != j`.

Generally:

```text
H_ij != H_ji
```

Direction is mathematical orientation, not automatic proof of causation.

## Sign branches

```text
B_ij = (sign rho_i, sign rho_j)
```

Branches:

- `++`
- `+-`
- `-+`
- `--`

## Complete state

```text
E_EEL2 = (forward field E*, inverse field H, branch field B)
```

For `n` nonzero normalized rates:

```text
relation_count = n(n - 1)
```

## Branch organization

```text
same_direction_fraction = f_++ + f_--
branch_entropy = -sum(f_b ln f_b) / ln(4)
sign_branch_consistency = 1 - branch_entropy
```

Consistency describes concentration of directional branch organization. It is not answer correctness.

## Field distance

For relations valid in both current and previous field:

```text
D_H = sqrt(mean([H_ij(current) - H_ij(previous)]^2))
```

Prototype bands:

```text
D_H < 0.35       STABLE
0.35 <= D_H < 1 MOVING
D_H >= 1         REORGANIZING
```

## Interpretation

Stable:

- similar relational pattern;
- potentially familiar or settled workload.

Moving:

- noticeable change;
- potentially task adjustment or changed depth.

Reorganizing:

- substantial relational change;
- potentially major adaptation, changed task/model, context pressure, output strain, truncation, or instability.

Reorganizing is not automatically negative.
