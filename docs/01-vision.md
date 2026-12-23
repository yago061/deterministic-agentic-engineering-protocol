# Vision

## Problem
A small shop works out its discounts by hand. It gets thresholds and rounding wrong, and it cannot explain an old invoice.

## Goals
1. The same input always produces the same invoice.
2. Every pricing rule has a spec people can read and a test that protects it.

## What it is not
A payment gateway or an accounting package.

## When two goals collide
Correctness, then traceability, then simplicity, then speed.

## How we will know it works
No invoice corrected by hand in a month.
