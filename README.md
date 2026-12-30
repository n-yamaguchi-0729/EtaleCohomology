# Étale cohomology

[![Lean verification](https://github.com/n-yamaguchi-0729/EtaleCohomology/actions/workflows/lean.yml/badge.svg?branch=main)](https://github.com/n-yamaguchi-0729/EtaleCohomology/actions/workflows/lean.yml)
[![Lean 4.37.0](https://img.shields.io/badge/Lean-4.37.0-235E77)](lean-toolchain)
[![Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-4B6A54)](LICENSE)

[Mathematical guide](https://n-yamaguchi-0729.github.io/NYLL/libraries/etale-cohomology/) · [Entry points](Nyll/All.lean) · [Full NYLL collection](https://github.com/n-yamaguchi-0729/NYLL) · [Source browser](https://n-yamaguchi-0729.github.io/NYLL/browse/)

This Lean library studies étale cohomology through cup products,
hyperplane sections and the action of Frobenius. It includes the rational
ℓ-adic hard Lefschetz theorem and the comparison with continuous group
cohomology for connected affine schemes in positive characteristic.

## Lefschetz theorems and duality

### [Hard Lefschetz for rational ℓ-adic cohomology](Nyll/EtaleCohomology/Lefschetz/HardLefschetz.lean#L37)

Cup product with the i-th power of the first Chern class of L gives an isomorphism from $H^{n-i}(X,\mathbf Q_\ell)$ to $H^{n+i}(X,\mathbf Q_\ell)(i)$. The Lean map uses compatible roots of unity over the base field to identify the Tate twist.

Let X be smooth and proper of pure dimension n over an algebraically closed field k, and let L be an ample line bundle on X. The prime ℓ must be invertible in k and 0 ≤ i ≤ n. X may be disconnected. The coefficients are rational.

### [Weak Lefschetz for an ample section](Nyll/EtaleCohomology/Lefschetz/Weak.lean#L78)

Let Y be the zero scheme of a global section of L. Restriction from X to Y on étale cohomology is an isomorphism in degrees q < m and injective in degree m, both with $\mathbf Z_\ell$ and with $\mathbf Q_\ell$ coefficients. The affine complement gives the vanishing needed for the restriction map.

X is a connected smooth proper scheme of pure dimension m + 1 over an algebraically closed field k. The line bundle L is ample and ℓ is a prime invertible in k. The section may have a singular zero scheme.

### [Poincaré duality in complementary degrees](Nyll/EtaleCohomology/Duality/RationalPoincare.lean#L48)

There is a single injective $\mathbf Q_\ell$-linear trace on H²ᵈ(X, $\mathbf Q_\ell$) with values in $\mathbf Q_\ell$ such that cup product followed by this trace gives a perfect pairing of Hᵃ(X, $\mathbf Q_\ell$) with Hᵇ(X, $\mathbf Q_\ell$) for every a + b = 2d. The statement gives existence without prescribing a normalization of the trace.

X is a connected smooth proper scheme of pure dimension d over an algebraically closed field. The prime ℓ is invertible in that field. The degrees a and b are nonnegative.

## Frobenius and fundamental groups

### [Weights and purity for geometric Frobenius](Nyll/EtaleCohomology/Frobenius/ProperWeights.lean#L83)

On degree i rational ℓ-adic cohomology after base change to an algebraic closure, the characteristic polynomial of geometric Frobenius has weights at most i. If X is smooth, it is pure of weight i, so every complex root has absolute value $|k|^{i/2}$. The upper bound also applies to singular proper schemes.

X is a connected Noetherian scheme proper over a finite field k of cardinality $p^q$, where p is prime. Fix ℓ prime with ℓ ≠ p, an algebraic closure of k, a geometric point of X, a nonnegative degree i and an embedding $\mathbf Q_\ell$ → ℂ. The formal statement takes X in a big étale site.

### [Achinger’s K(π,1) theorem for affine schemes](Nyll/EtaleCohomology/KPiOne/AffineComparison.lean#L33)

The natural map from continuous group cohomology $H^q(\pi_1^{\mathrm{ét}}(X,x),F_x)$ to $H^q_{\mathrm{ét}}(X,F)$ is an isomorphism. Thus the étale fundamental group and the stalk recover every cohomology group with these coefficients.

X is any connected affine scheme over 𝔽ₚ for a prime p. Take any geometric point x, any finite locally constant sheaf F of abelian groups on the small étale site, and any q ≥ 0. There is no finite type restriction or prime-to-p assumption on F.

## Further reading

[Achinger paper index](Nyll/Papers/Achinger17WildRamification.lean)

## Use this library

The [toolchain](lean-toolchain) selects **Lean 4.37.0**. The
[manifest](lake-manifest.json) pins [Mathlib](https://github.com/leanprover-community/mathlib4/tree/b19a33db3379b26e9dd8e640ee93c4f0548fca0a) at `b19a33db3379` and [Stacks](https://github.com/n-yamaguchi-0729/Stacks/tree/eb0a4de82637b391b4d9847df34c25de628507db) at `eb0a4de82637`.
Use one `Nyll` dependency per project. To combine distributions, use
[NYLL](https://github.com/n-yamaguchi-0729/NYLL) instead.

Add this block to the consuming project's `lakefile.toml`.

```toml
[[require]]
name = "Nyll"
git = "https://github.com/n-yamaguchi-0729/EtaleCohomology.git"
rev = "main"
```

Run `lake update Nyll` in the consuming project and commit its generated
`lake-manifest.json` to keep the resolved revisions. For the entire
distribution use `import Nyll`. For a narrower import, choose the line
you need from these examples.

```lean
import Nyll.EtaleCohomology.All
import Nyll.Papers.Achinger17WildRamification
```

## Build and verification

Run these commands from the root of a checkout with the committed manifest.

```sh
lake exe cache get
lake --wfail build +Nyll
```

The first command fetches Mathlib’s cache. The second builds the `Nyll`
entry point and its imports with warnings treated as failures. This edition
contains **1,563 Lean source files** and depends on **20,768 Stacks modules**
through direct and transitive imports. These are source counts.

For verification, check the Lean build, the declaration audit, NanoDa and
Lean kernel replay in the [workflow](https://github.com/n-yamaguchi-0729/EtaleCohomology/actions/workflows/lean.yml).
Inspect the run for the exact commit and the outcome of each stage.
The Lean declarations specify the statements and assumptions.
Their mathematical interpretation requires separate review.

## Authorship and license

[Naganori Yamaguchi](https://github.com/n-yamaguchi-0729) sets the mathematical goals and scope, directs development and maintains NYLL. OpenAI Codex wrote the original NYLL code under his direction.

<!-- nyll-publication:credits:begin -->
Original NYLL code and documentation are copyright © 2026 Naganori Yamaguchi and released under the [Apache License 2.0](LICENSE), except where a file specifies otherwise. See [NOTICE](NOTICE) for third-party credits. Upstream authors retain their rights. An absent copyright notice does not transfer ownership to NYLL.

The source history includes work from [Anthropic’s Fermat’s Last Theorem project](https://github.com/anthropics/fermats-last-theorem), earlier FLT contributors and Mathlib. The source maps in this distribution preserve the upstream notices and earlier attributions.

[pi1 attribution](Nyll/EtaleFundamentalGroups/Pi1/ATTRIBUTION.md) · [License](Nyll/EtaleFundamentalGroups/Pi1/LICENSE) · [Historical source manifest](Nyll/EtaleFundamentalGroups/Pi1/UPSTREAM.json)
<!-- nyll-publication:credits:end -->
