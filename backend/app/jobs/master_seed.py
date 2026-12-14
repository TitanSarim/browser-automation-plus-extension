"""Canonical master profile data matching linkedin-automation / existing resumes."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlmodel import Session

from ..models import MasterProfile, Profile

# Structured from Muhammad_Sarim_FullStack_Developer.pdf + reference seed bullets.
MASTER_PROFILE_DATA = {
    "full_name": "Muhammad Sarim",
    "email": "Sarimxahid123@gmail.com",
    "phone": "+966 5303 60214 (Call) | +966 5303 60214 (WhatsApp)",
    "location": "Riyadh, KSA (Transferable Iqama)",
    "linkedin_url": "https://www.linkedin.com/in/muhammad-sarim/",
    "portfolio_url": "https://github.com/TitanSarim",
    "github_url": "https://github.com/TitanSarim",
    "tagline": "Versatile & Results-Driven Full-Stack Development Engineer",
    "summary": (
        "Full Stack Developer with over 6+ years of experience building scalable, high-performance "
        "applications using React, Next.js, Django, and Node.js. Skilled in cloud deployment (AWS), "
        "secure API design, and micro-services using Redis and Rabbit-MQ, with a strong focus on "
        "performance, maintainability, and great user experiences."
    ),
    "interpersonal_skills": (
        "Communication -- Critical Thinking -- Problem Solving -- Collaboration -- "
        "Attention to Detail -- Leadership"
    ),
    "skills": {
        "languages": [
            "JavaScript (ES6+)",
            "TypeScript",
            "Go",
            "Python",
            "SQL",
            "GraphQL",
            "C#",
            ".NET",
        ],
        "frontend": [
            "React",
            "Next.js",
            "Angular",
            "React Native",
            "Redux",
            "Tailwind CSS",
            "Material UI",
            "Vue",
            "Expo",
            "TypeScript",
        ],
        "backend": [
            "Node.js",
            "NestJS",
            "Django",
            "Strapi",
            "Express.js",
            "RabbitMQ",
            "Redis",
            "Kafka",
            "ASP.NET",
            "DotNet",
        ],
        "data": [
            "MongoDB",
            "DynamoDB",
            "PostgreSQL",
            "MySQL",
            "Cosmos DB",
            "Redis",
            "Google BigQuery",
        ],
        "cloud_devops": [
            "AWS (S3, EC2, RDS, Lambda, Cognito, SQS)",
            "Kubernetes",
            "Docker",
            "Jenkins",
            "CI/CD Pipelines",
            "Terraform",
        ],
        "api_integration": [
            "RESTful APIs",
            "Microservices",
            "Event-Driven Architecture",
            "OAuth2",
            "Webhooks",
            "Cron Jobs",
            "System Integration",
        ],
        "engineering": [
            "Unit Testing (Jest)",
            "Agile/Scrum",
            "TDD",
            "Performance Optimization",
            "Code Review",
            "Monolith & Microservices",
        ],
    },
    "experiences": [
        {
            "company": "Jazi - (E-commerce Platform)",
            "title": "Software Engineer",
            "location": "KSA",
            "date_range": "11/2025 - Present",
            "technologies": (
                "Vue, React.js, React Native, Expo, Next.js, TypeScript, Node.js, NestJS, "
                "Express.js, Django, Socket.IO, Cognito, Microservices, Kafka, OAuth2, Webhooks, "
                "SQS, AWS (S3, EC2, RDS, Lambda), Kubernetes, Docker, Jenkins, CI/CD, Terraform, "
                "PostgreSQL, DynamoDB, Jest"
            ),
            "bullets": [
                "Led the architecture and development of a scalable e-commerce platform, owning core systems including Order Management System (OMS) and Warehouse Management System (WMS).",
                "Designed and implemented event-driven microservices using Kafka and AWS services to ensure high availability and system scalability.",
                "Engineered complex order workflows covering order processing, inventory synchronization, fulfillment, and real-time tracking.",
                "Built high-performance backend systems using PostgreSQL and DynamoDB for handling large-scale transactional data.",
                "Developed internal marketing and campaign management platform enabling business teams to operate independently without engineering dependency.",
                "Led backend architecture decisions and collaborated cross-functionally with product, operations, and frontend teams.",
                "Mentored engineers and ensured delivery of production-grade, maintainable, and scalable systems.",
            ],
        },
        {
            "company": "Byte Legion",
            "title": "Software Engineer",
            "location": "Hybrid, USA",
            "date_range": "9/2023 - 11/2024 Rejoin 5/2025 - 10/2025",
            "technologies": (
                "Vue, React.js, React Native, Expo, Next.js, TypeScript, Node.js, NestJS, "
                "Express.js, Django, Socket.IO, Microservices, Kafka, OAuth2, Webhooks, Cron Jobs, "
                "AWS (S3, EC2, RDS, Lambda), Kubernetes, Docker, Jenkins, CI/CD, Terraform, Jest"
            ),
            "bullets": [
                "Collaboration and mentoring cross-functional teams to deliver complex software projects on schedule.",
                "Directed full-stack development and lifecycle management of web and mobile applications with real-time communication features.",
                "Architected secure, high-performance systems and optimized APIs, micro-services, and integrations for seamless interoperability.",
                "Integrated and maintained cloud infrastructure, CI/CD pipelines, and containerized deployments to enhance scalability and efficiency.",
                "Applied Agile methodologies while upholding code quality, performance optimization, and continuous improvement of deployed solutions.",
            ],
        },
        {
            "company": "DU Telecom",
            "title": "Integration Engineer",
            "location": "Dubai, UAE",
            "date_range": "12/2024 - 4/2025",
            "technologies": (
                "Next.js (SSR), React.js, Node.js, Strapi, RESTful APIs, PostgreSQL, Google BigQuery, "
                "Microservices, TDD, AWS (S3, EC2, Lambda), CI/CD"
            ),
            "bullets": [
                "Led the development of a high-performing front-end interface, increasing user engagement and client satisfaction.",
                "Enhanced backend APIs and migrated legacy systems to the cloud, improving scalability and reducing costs.",
                "Streamlined content management through a headless CMS, enabling faster and more efficient content updates.",
                "Collaborated with cross-functional teams to deliver multiple web applications on schedule while mentoring junior developers.",
            ],
        },
        {
            "company": "CodeSix",
            "title": "Software Engineer",
            "location": "Lahore, Pak",
            "date_range": "06/2021 - 08/2023",
            "technologies": "Python, Django, Node.js, React, PostgreSQL, Docker, Git, REST APIs",
            "bullets": [
                "Developed responsive web applications and RESTful backend APIs utilizing Node.js, Express, Python/Django, and PostgreSQL.",
                "Built reusable frontend components and optimized database schemas to enhance query latency and throughput.",
                "Integrated payment gateways, notification microservices, and third-party authentication protocols.",
            ],
        },
        {
            "company": "Systems Limited",
            "title": "Jr Software Engineer",
            "location": "Lahore, Pak",
            "date_range": "01/2020 - 05/2021",
            "technologies": "Java, Spring Boot, JavaScript, SQL, Git, Jira",
            "bullets": [
                "Contributed to enterprise software modules, writing unit tests and developing core service endpoints.",
                "Participated in agile sprints, bug fixes, and backend performance improvements for client enterprise systems.",
            ],
        },
    ],
    "projects": [
        {
            "name": "Multi-tenant E-commerce OMS / WMS Platform",
            "role": "Lead Full-Stack Engineer",
            "date_range": "2025",
            "technologies": [
                "Next.js",
                "NestJS",
                "PostgreSQL",
                "Kafka",
                "AWS",
                "Docker",
                "Kubernetes",
            ],
            "bullets": [
                "Designed order-to-fulfillment workflows with inventory sync, allocation, and real-time shipment tracking.",
                "Built event-driven services on Kafka/SQS to keep OMS and WMS consistent under peak traffic.",
                "Delivered admin dashboards and APIs used by operations teams without engineering bottlenecks.",
            ],
        },
        {
            "name": "Real-time Collaboration Suite (Web + Mobile)",
            "role": "Full-Stack Engineer",
            "date_range": "2023 -- 2024",
            "technologies": [
                "React",
                "React Native",
                "Node.js",
                "Socket.IO",
                "MongoDB",
                "AWS",
            ],
            "bullets": [
                "Shipped web and Expo mobile clients with live messaging, presence, and notification pipelines.",
                "Hardened auth (OAuth2/JWT) and API rate limits for multi-tenant workspaces.",
                "Improved p95 API latency through query tuning, caching, and background job offloading.",
            ],
        },
        {
            "name": ".NET + Angular Internal Operations Portal",
            "role": "Full-Stack Developer",
            "date_range": "2022 -- 2023",
            "technologies": [
                "C#",
                "ASP.NET Core",
                "Angular",
                "TypeScript",
                "SQL Server",
                "REST APIs",
            ],
            "bullets": [
                "Implemented Angular SPA modules with typed services against ASP.NET Core REST APIs.",
                "Modeled SQL Server schemas and stored procedures for reporting and operational CRUD flows.",
                "Applied SOLID/OOP patterns, code reviews, and clean-code practices across shared libraries.",
            ],
        },
        {
            "name": "Telecom Content & Analytics Hub",
            "role": "Integration Engineer",
            "date_range": "2024 -- 2025",
            "technologies": [
                "Next.js",
                "Node.js",
                "Strapi",
                "PostgreSQL",
                "BigQuery",
                "AWS Lambda",
            ],
            "bullets": [
                "Migrated legacy content APIs to a headless CMS and SSR frontend for faster editorial updates.",
                "Wired analytics pipelines into BigQuery for product and engagement reporting.",
                "Automated CI/CD deploys for frontend and serverless backend workers.",
            ],
        },
    ],
    "education": [
        "Bachelor's In Software Engineering (BSSE)",
        "MBA In Supply Chain Management (on-going)",
    ],
    "certifications": [
        "AWS Certified Solutions Architect",
        "Google Certified MySQL",
        "MongoDB Certified Document Model",
        "Cisco Certified CyberOps Associate",
    ],
}

FLAT_SKILLS = (
    "JavaScript, TypeScript, React, Next.js, Angular, Node.js, NestJS, Django, Python, Go, "
    "PostgreSQL, MongoDB, DynamoDB, Kafka, Redis, AWS, Docker, Kubernetes, C#, .NET, ASP.NET"
)


def apply_master_seed(session: Session) -> MasterProfile:
    data = MASTER_PROFILE_DATA
    mp = session.get(MasterProfile, 1)
    if mp is None:
        mp = MasterProfile(id=1)
        session.add(mp)

    mp.full_name = data["full_name"]
    mp.email = data["email"]
    mp.phone = data["phone"]
    mp.location = data["location"]
    mp.linkedin_url = data["linkedin_url"]
    mp.portfolio_url = data["portfolio_url"]
    mp.github_url = data.get("github_url") or data["portfolio_url"]
    mp.summary = data["summary"]
    mp.skills_json = json.dumps(data["skills"])
    mp.experiences_json = json.dumps(data["experiences"])
    mp.education_json = json.dumps(data["education"])
    mp.certifications_json = json.dumps(data["certifications"])
    mp.projects_json = json.dumps(data.get("projects") or [])
    mp.updated_at = datetime.now(timezone.utc)
    session.add(mp)

    profile = session.get(Profile, 1)
    if profile is None:
        profile = Profile(id=1)
        session.add(profile)
    profile.full_name = mp.full_name
    profile.email = mp.email
    profile.phone = mp.phone
    profile.location = mp.location
    profile.current_title = "Full Stack Developer"
    profile.experience_years = "6+"
    profile.linkedin_url = mp.linkedin_url
    profile.portfolio_url = mp.portfolio_url
    profile.skills = FLAT_SKILLS
    profile.summary = mp.summary
    profile.cv_template = profile.cv_template or "sarim_2page"
    if profile.cv_template in ("executive", "classic", "modern", "minimal"):
        profile.cv_template = "sarim_2page"
    profile.cover_template = profile.cover_template or "classic_letter"
    session.add(profile)
    session.commit()
    session.refresh(mp)
    return mp
