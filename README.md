
<div align="center">

# 🌍 Multi-Modal Global Supply Chain Carbon Audit
### & Dynamic Logistics Matrix

**A Database Management System Project**

<p>
  <img src="https://img.shields.io/badge/SQL-Database-blue?style=for-the-badge&logo=database"/>
  <img src="https://img.shields.io/badge/Oracle-Database-F80000?style=for-the-badge&logo=oracle"/>
  <img src="https://img.shields.io/badge/DBMS-Project-success?style=for-the-badge"/>
  <img src="https://img.shields.io/badge/Sustainability-Carbon%20Audit-green?style=for-the-badge"/>
</p>

</div>

---

## 📌 Project Overview

The **Multi-Modal Global Supply Chain Carbon Audit & Dynamic Logistics Matrix** is a database-driven framework designed to support Scope 3 carbon emission auditing and logistics route evaluation.

The system focuses on organizing supply chain information, calculating transportation-related carbon emissions, and evaluating logistics alternatives based on operational cost, delivery time, and environmental impact.

It uses relational database concepts, automated database operations, integrity constraints, and indexing techniques to support efficient data management and query execution.

## 🎯 Objectives

- Design a structured relational database for supply chain operations.
- Organize carrier, shipment, transit, and carbon emission information.
- Automate carbon emission calculations using database triggers.
- Maintain data consistency through constraints and referential integrity.
- Improve query performance through composite B-Tree indexing.
- Evaluate logistics routes using cost, time, and carbon emission factors.

## ⚙️ Technologies Used

| Technology | Purpose |
|---|---|
| SQL | Database queries and operations |
| Oracle Database | Relational database management |
| Database Triggers | Automated emission calculations |
| 3NF | Relational database normalization |
| B-Tree Indexing | Query optimization |
| GLEC Framework | Emission calculation methodology |

## 🏗️ Database Architecture

The database is organized around four primary relational entities:

### 1. CARRIERS
Stores information about transportation carriers.

### 2. SHIPMENTS
Maintains shipment-related records and associated information.

### 3. TRANSIT_LEGS
Stores individual transportation legs involved in shipment movement.

### 4. CARBON_EMISSIONS
Maintains calculated carbon emission information associated with transportation activities.

The relational design uses primary keys, foreign keys, and integrity constraints to maintain consistency between records.

## 🔄 Core Implementation

### Database Normalization
- Structured the relational schema using Third Normal Form (3NF).
- Reduced unnecessary data redundancy.
- Established relationships between the major entities.

### Automated Carbon Calculation
- Implemented database triggers for automated emission calculations.
- Used GLEC-based emission calculation methodology.
- Connected emission calculations with transportation records.

### Query Optimization
- Implemented composite B-Tree indexing for efficient route lookup.
- Used indexing to improve database query execution.

### Dynamic Logistics Matrix
The logistics evaluation framework considers three major factors:

- **Operational Cost:** Transportation-related expenditure.
- **Delivery Time:** Estimated shipment delivery duration.
- **Carbon Emissions:** Environmental impact of transportation.

These factors support comparison of alternative logistics routes.

## 📊 Performance Evaluation

The project report records the following query execution measurements:

| Measurement | Execution Time |
|---|---:|
| Unindexed baseline | 450 ms |
| Optimized query | 31.5 ms |

The reported measurements demonstrate the performance improvement achieved in the tested query scenario.

## 📂 Project Structure

```text
Supply-Chain-Carbon-Audit/
│
├── README.md
│
├── sql/
│   ├── schema.sql
│   ├── tables.sql
│   ├── constraints.sql
│   ├── triggers.sql
│   ├── indexes.sql
│   ├── sample_data.sql
│   └── queries.sql
│
├── documentation/
│   ├── project-report.pdf
│   └── architecture/
│
└── screenshots/
    ├── database-tables/
    ├── query-results/
    └── performance/
```

*The structure above is a suggested organization. Add only files that are actually part of your implementation.*

## 🚀 How to Run

1. Install and configure Oracle Database.
2. Open SQL*Plus or Oracle SQL Developer.
3. Connect to your database schema.
4. Execute the SQL scripts in the required dependency order.
5. Insert the sample records.
6. Execute the database queries and examine the results.

## 🔮 Future Enhancements

- Integration with real-time GPS and AIS transportation data.
- Interactive logistics visualization dashboard.
- Advanced multi-objective route optimization.
- Expanded carbon emission reporting and analytics.

## 👨‍💻 Author

**Arnav Dubey**

Computer Science and Engineering  
Vellore Institute of Technology

[LinkedIn](https://www.linkedin.com/in/arnavdubey24/) | [GitHub](https://github.com/arnavdubey198)

---

<div align="center">

### 🌱 Building technology for more sustainable supply chains.

</div>
