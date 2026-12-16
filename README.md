# ReleaseGuard AI

<div align="center">

**Evidence-backed release risk analysis for modern QA teams**

[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)

</div>

## Overview

**ReleaseGuard AI** helps QA and release teams turn change signals into
actionable risk assessments. It combines hybrid retrieval, local embeddings,
LLM analysis, and deterministic scoring to explain *what changed*, *why it
may be risky*, and *which evidence supports the decision*.

## Highlights

- **Hybrid retrieval** across code and release context
- **Evidence-grounded responses** with traceable supporting data
- **Deterministic risk scoring** for consistent, explainable decisions
- **LLM-assisted analysis** for nuanced release-impact insights
- **QA-focused workflow** designed for release readiness reviews

## Tech Stack

| Area | Technology |
| --- | --- |
| Backend API | FastAPI |
| Retrieval & Vector Search | Qdrant |
| Embeddings | Ollama |
| Database | PostgreSQL |
| LLM | Ollama / compatible hosted or local models |
| Frontend | React |
| Language | TypeScript |
| Architecture | RAG (Retrieval-Augmented Generation) |

## How It Works

1. Release changes and QA context are collected.
2. Relevant information is retrieved using hybrid search.
3. An embedding model prepares text for semantic matching.
4. The LLM analyzes the retrieved evidence.
5. Deterministic scoring produces a transparent risk assessment.
6. Supporting evidence is presented with the final recommendation.

## Repository Status

This repository currently contains project documentation. Application source,
setup scripts, and environment examples will be added as the implementation
matures.

## Project Vision

ReleaseGuard AI is designed to improve confidence in release decisions by
making risk analysis explainable, evidence-backed, and repeatable.
