"""Seed realistic MediStock data (categories, suppliers, 500 medicines, purchases, sales)."""

import os
import random
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_DIR)
os.chdir(PROJECT_DIR)

from app import (  # noqa: E402
    Category,
    Medicine,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
    Supplier,
    app,
    db,
)

CATEGORIES = [
    ("Analgesics & Antipyretics", "Pain relievers, fever reducers, and anti-inflammatory agents."),
    ("Antibiotics & Antibacterials", "Broad- and narrow-spectrum antibacterial therapies."),
    ("Cardiovascular", "Antihypertensives, statins, beta-blockers, and antiplatelets."),
    ("Antidiabetics", "Oral hypoglycemics, insulins, and glycemic control agents."),
    ("Gastrointestinal", "Acid reducers, antiemetics, antispasmodics, and GI care."),
    ("Respiratory & Antihistamines", "Bronchodilators, allergy relief, and cough preparations."),
    ("Vitamins & Supplements", "Essential vitamins, minerals, electrolytes, and nutritional support."),
    ("Dermatology & Topicals", "Antifungal, antibacterial, and soothing skin preparations."),
    ("Neurology & Psychiatry", "Anticonvulsants, migraine care, and neuro-therapeutic agents."),
    ("Ophthalmology & ENT", "Sterile eye drops, ear drops, and nasal sprays."),
    ("Pediatrics", "Age-appropriate syrups, drops, and pediatric formulations."),
    ("First Aid & Surgical Supplies", "Antiseptics, dressings, syringes, and wound care."),
]

SUPPLIERS = [
    ("MedLine Pharma Distributors", "Arjun Mehta", "+1-800-555-0141", "orders@medlinepharma.example", "420 Commerce Pkwy, Suite 200"),
    ("Apex Healthcare Supply", "Priya Nair", "+1-800-555-0142", "supply@apexhealth.example", "88 Industrial Blvd, Bldg B"),
    ("NovaCare Pharmaceuticals", "David Chen", "+1-800-555-0143", "dispatch@novacare.example", "1500 Meridian Dr"),
    ("SunBridge Medical Logistics", "Elena Rodriguez", "+1-800-555-0144", "sales@sunbridgemed.example", "712 Harbor View Rd"),
    ("Meridian Pharma Wholesale", "Karan Kapoor", "+1-800-555-0145", "wholesale@meridianrx.example", "295 Oakridge Ave"),
    ("Crescent BioMed Supply", "Hannah Brooks", "+1-800-555-0146", "care@crescentbiomed.example", "640 Tech Park Way"),
    ("BioHealth Distributors", "Samuel Okafor", "+1-800-555-0147", "rx@biohealthdist.example", "905 Gateway Center"),
    ("Harborview Pharma Group", "Neha Sharma", "+1-800-555-0148", "fulfillment@harborviewrx.example", "118 Portside Ln"),
    ("Pinnacle Clinical Supply", "Lucas Miller", "+1-800-555-0149", "desk@pinnacleclinical.example", "330 Summit Rd"),
    ("Evergreen Rx Logistics", "Sophia Patel", "+1-800-555-0150", "support@evergreenrx.example", "510 Cedar Valley Rd"),
]

# Catalog per category: (drug_base, variants[(strength, form)], base_cost)
CATALOG = {
    "Analgesics & Antipyretics": [
        ("Paracetamol", [("500mg", "Tablet"), ("650mg", "Tablet"), ("1000mg", "IV Infusion"), ("250mg/5mL", "Suspension")], 1.80),
        ("Ibuprofen", [("200mg", "Tablet"), ("400mg", "Tablet"), ("600mg", "Tablet"), ("100mg/5mL", "Syrup")], 2.40),
        ("Diclofenac Sodium", [("50mg", "Tablet"), ("75mg", "SR Tablet"), ("100mg", "SR Tablet"), ("75mg/3mL", "Injection")], 3.10),
        ("Naproxen", [("250mg", "Tablet"), ("500mg", "Tablet")], 3.60),
        ("Aceclofenac", [("100mg", "Tablet"), ("200mg", "SR Tablet")], 3.20),
        ("Ketorolac Tromethamine", [("10mg", "Tablet"), ("30mg/mL", "Injection")], 4.10),
        ("Meloxicam", [("7.5mg", "Tablet"), ("15mg", "Tablet")], 3.90),
        ("Celecoxib", [("100mg", "Capsule"), ("200mg", "Capsule")], 5.40),
        ("Etoricoxib", [("60mg", "Tablet"), ("90mg", "Tablet"), ("120mg", "Tablet")], 5.80),
        ("Tramadol", [("50mg", "Capsule"), ("100mg", "SR Tablet")], 4.70),
        ("Mefenamic Acid", [("250mg", "Capsule"), ("500mg", "Tablet")], 2.90),
        ("Aspirin", [("75mg", "EC Tablet"), ("150mg", "EC Tablet"), ("325mg", "Tablet")], 1.50),
        ("Nimesulide", [("100mg", "Tablet")], 2.10),
        ("Piroxicam", [("20mg", "Capsule"), ("20mg", "Dispersible Tablet")], 2.80),
    ],
    "Antibiotics & Antibacterials": [
        ("Amoxicillin", [("250mg", "Capsule"), ("500mg", "Capsule"), ("125mg/5mL", "Dry Syrup")], 4.20),
        ("Amoxicillin-Clavulanate", [("375mg", "Tablet"), ("625mg", "Tablet"), ("1000mg", "Tablet"), ("228.5mg/5mL", "Suspension")], 7.50),
        ("Azithromycin", [("250mg", "Tablet"), ("500mg", "Tablet"), ("200mg/5mL", "Suspension")], 6.40),
        ("Ciprofloxacin", [("250mg", "Tablet"), ("500mg", "Tablet"), ("750mg", "Tablet"), ("200mg/100mL", "IV Infusion")], 4.80),
        ("Levofloxacin", [("250mg", "Tablet"), ("500mg", "Tablet"), ("750mg", "Tablet")], 6.10),
        ("Cefixime", [("100mg", "DT Tablet"), ("200mg", "Tablet"), ("400mg", "Capsule"), ("100mg/5mL", "Dry Syrup")], 6.90),
        ("Cefuroxime Axetil", [("250mg", "Tablet"), ("500mg", "Tablet")], 8.20),
        ("Ceftriaxone", [("500mg", "Injection"), ("1g", "Injection"), ("2g", "Injection")], 7.40),
        ("Cefpodoxime Proxetil", [("100mg", "Tablet"), ("200mg", "Tablet")], 7.10),
        ("Cephalexin", [("250mg", "Capsule"), ("500mg", "Capsule")], 4.50),
        ("Doxycycline", [("100mg", "Capsule"), ("100mg", "Tablet")], 3.60),
        ("Clarithromycin", [("250mg", "Tablet"), ("500mg", "Tablet")], 8.90),
        ("Metronidazole", [("200mg", "Tablet"), ("400mg", "Tablet"), ("500mg/100mL", "IV Infusion")], 2.70),
        ("Clindamycin", [("150mg", "Capsule"), ("300mg", "Capsule")], 7.80),
        ("Nitrofurantoin", [("100mg", "SR Capsule")], 5.10),
        ("Linezolid", [("600mg", "Tablet")], 16.50),
        ("Ofloxacin", [("200mg", "Tablet"), ("400mg", "Tablet")], 4.10),
    ],
    "Cardiovascular": [
        ("Amlodipine", [("2.5mg", "Tablet"), ("5mg", "Tablet"), ("10mg", "Tablet")], 2.30),
        ("Telmisartan", [("20mg", "Tablet"), ("40mg", "Tablet"), ("80mg", "Tablet")], 4.40),
        ("Losartan Potassium", [("25mg", "Tablet"), ("50mg", "Tablet"), ("100mg", "Tablet")], 3.80),
        ("Enalapril Maleate", [("2.5mg", "Tablet"), ("5mg", "Tablet"), ("10mg", "Tablet")], 2.60),
        ("Ramipril", [("2.5mg", "Capsule"), ("5mg", "Capsule"), ("10mg", "Capsule")], 3.90),
        ("Atenolol", [("25mg", "Tablet"), ("50mg", "Tablet"), ("100mg", "Tablet")], 2.10),
        ("Metoprolol Succinate", [("25mg", "ER Tablet"), ("50mg", "ER Tablet"), ("100mg", "ER Tablet")], 4.20),
        ("Bisoprolol", [("2.5mg", "Tablet"), ("5mg", "Tablet")], 4.60),
        ("Carvedilol", [("3.125mg", "Tablet"), ("6.25mg", "Tablet"), ("12.5mg", "Tablet")], 4.80),
        ("Atorvastatin", [("10mg", "Tablet"), ("20mg", "Tablet"), ("40mg", "Tablet"), ("80mg", "Tablet")], 5.20),
        ("Rosuvastatin", [("5mg", "Tablet"), ("10mg", "Tablet"), ("20mg", "Tablet"), ("40mg", "Tablet")], 6.10),
        ("Clopidogrel", [("75mg", "Tablet"), ("150mg", "Tablet")], 4.90),
        ("Furosemide", [("20mg", "Tablet"), ("40mg", "Tablet"), ("20mg/2mL", "Injection")], 2.00),
        ("Spironolactone", [("25mg", "Tablet"), ("50mg", "Tablet")], 3.50),
        ("Hydrochlorothiazide", [("12.5mg", "Tablet"), ("25mg", "Tablet")], 1.90),
        ("Nitroglycerin", [("2.6mg", "SR Tablet"), ("6.4mg", "SR Tablet")], 4.30),
    ],
    "Antidiabetics": [
        ("Metformin HCl", [("500mg", "Tablet"), ("500mg", "SR Tablet"), ("850mg", "Tablet"), ("1000mg", "SR Tablet")], 2.80),
        ("Glimepiride", [("1mg", "Tablet"), ("2mg", "Tablet"), ("4mg", "Tablet")], 3.40),
        ("Gliclazide", [("40mg", "Tablet"), ("60mg", "MR Tablet"), ("80mg", "Tablet")], 4.10),
        ("Sitagliptin", [("50mg", "Tablet"), ("100mg", "Tablet")], 12.40),
        ("Vildagliptin", [("50mg", "Tablet")], 9.80),
        ("Empagliflozin", [("10mg", "Tablet"), ("25mg", "Tablet")], 15.20),
        ("Dapagliflozin", [("5mg", "Tablet"), ("10mg", "Tablet")], 14.10),
        ("Pioglitazone", [("15mg", "Tablet"), ("30mg", "Tablet")], 4.50),
        ("Voglibose", [("0.2mg", "Tablet"), ("0.3mg", "Tablet")], 4.20),
        ("Insulin Glargine", [("100U/mL", "Prefilled Pen"), ("100U/mL", "Vial")], 24.50),
        ("Insulin Aspart", [("100U/mL", "FlexPen")], 22.80),
        ("Human Regular Insulin", [("40IU/mL", "Vial"), ("100IU/mL", "Cartridge")], 13.50),
        ("Glipizide", [("5mg", "Tablet"), ("10mg", "ER Tablet")], 2.90),
    ],
    "Gastrointestinal": [
        ("Omeprazole", [("20mg", "Capsule"), ("40mg", "Capsule"), ("40mg", "IV Injection")], 3.20),
        ("Pantoprazole", [("20mg", "Tablet"), ("40mg", "Tablet"), ("40mg", "IV Vial")], 3.90),
        ("Esomeprazole", [("20mg", "Capsule"), ("40mg", "Capsule")], 5.10),
        ("Rabeprazole", [("10mg", "Tablet"), ("20mg", "Tablet")], 4.30),
        ("Famotidine", [("20mg", "Tablet"), ("40mg", "Tablet")], 2.50),
        ("Ondansetron", [("4mg", "MD Tablet"), ("8mg", "Tablet"), ("2mg/mL", "Injection")], 3.80),
        ("Domperidone", [("10mg", "Tablet"), ("30mg", "SR Capsule")], 2.60),
        ("Metoclopramide", [("10mg", "Tablet"), ("5mg/mL", "Injection")], 2.10),
        ("Loperamide", [("2mg", "Capsule")], 1.90),
        ("Dicyclomine HCl", [("10mg", "Tablet"), ("20mg", "Tablet")], 2.40),
        ("Drotaverine", [("40mg", "Tablet"), ("80mg", "Tablet")], 3.50),
        ("Lactulose", [("10g/15mL", "Oral Solution 200mL"), ("10g/15mL", "Oral Solution 450mL")], 6.20),
        ("Bisacodyl", [("5mg", "EC Tablet"), ("10mg", "Suppository")], 2.20),
        ("Sucralfate", [("1g/10mL", "Suspension 200mL"), ("1g", "Tablet")], 5.40),
        ("Rifaximin", [("200mg", "Tablet"), ("400mg", "Tablet"), ("550mg", "Tablet")], 13.80),
    ],
    "Respiratory & Antihistamines": [
        ("Cetirizine", [("5mg", "Tablet"), ("10mg", "Tablet"), ("5mg/5mL", "Syrup")], 1.90),
        ("Levocetirizine", [("5mg", "Tablet"), ("2.5mg/5mL", "Syrup")], 2.70),
        ("Loratadine", [("10mg", "Tablet"), ("5mg/5mL", "Syrup")], 2.50),
        ("Fexofenadine", [("120mg", "Tablet"), ("180mg", "Tablet")], 4.60),
        ("Montelukast", [("4mg", "Chewable Tablet"), ("5mg", "Chewable Tablet"), ("10mg", "Tablet")], 5.20),
        ("Salbutamol", [("100mcg", "MDI Inhaler"), ("2mg", "Tablet"), ("4mg", "Tablet"), ("2.5mg/2.5mL", "Respules")], 4.90),
        ("Budesonide", [("200mcg", "Inhaler"), ("0.5mg/2mL", "Nebulizer Respules"), ("1mg/2mL", "Respules")], 8.80),
        ("Fluticasone Propionate", [("50mcg", "Nasal Spray"), ("125mcg", "Inhaler"), ("250mcg", "Inhaler")], 10.40),
        ("Formoterol-Budesonide", [("6/100mcg", "Rotacaps"), ("6/200mcg", "Inhaler"), ("6/400mcg", "Inhaler")], 12.60),
        ("Tiotropium Bromide", [("18mcg", "Rotacaps"), ("9mcg", "Inhaler")], 13.20),
        ("Ambroxol", [("30mg", "Tablet"), ("30mg/5mL", "Syrup"), ("75mg", "SR Capsule")], 3.10),
        ("Acetylcysteine", [("600mg", "Effervescent Tablet"), ("200mg", "Sachet")], 5.60),
        ("Dextromethorphan", [("15mg/5mL", "Cough Syrup 100mL")], 3.80),
    ],
    "Vitamins & Supplements": [
        ("Cholecalciferol (Vitamin D3)", [("1000 IU", "Softgel"), ("2000 IU", "Softgel"), ("60000 IU", "Softgel"), ("60000 IU", "Sachet")], 4.20),
        ("Methylcobalamin (Vitamin B12)", [("500mcg", "Tablet"), ("1500mcg", "Tablet"), ("1500mcg/mL", "Injection")], 4.80),
        ("Ascorbic Acid (Vitamin C)", [("500mg", "Chewable Tablet"), ("1000mg", "Effervescent Tablet")], 2.60),
        ("Folic Acid", [("5mg", "Tablet")], 1.40),
        ("Ferrous Ascorbate + Folic Acid", [("100mg/1.5mg", "Tablet"), ("30mg/500mcg", "Syrup")], 3.90),
        ("Calcium Carbonate + Vitamin D3", [("500mg/250IU", "Tablet"), ("500mg/500IU", "Tablet")], 3.70),
        ("Zinc Sulfate", [("20mg", "Dispersible Tablet"), ("50mg", "Capsule")], 2.10),
        ("B-Complex Forte", [("Standard", "Capsule"), ("Standard", "Syrup 200mL")], 2.80),
        ("Omega-3 Fatty Acids", [("1000mg", "Softgel Capsule")], 6.90),
        ("Magnesium Glycinate", [("400mg", "Tablet")], 7.40),
        ("Oral Rehydration Salts (ORS)", [("20.5g", "Sachet"), ("200mL", "Tetra Pack")], 0.90),
        ("Multivitamin + Minerals", [("Daily", "Tablet"), ("Drops 30mL", "Oral Drops")], 4.50),
    ],
    "Dermatology & Topicals": [
        ("Clotrimazole", [("1%", "Cream 30g"), ("1%", "Dusting Powder 100g"), ("1%", "Lotion 30mL")], 2.90),
        ("Mupirocin", [("2%", "Ointment 5g"), ("2%", "Ointment 15g")], 5.40),
        ("Fusidic Acid", [("2%", "Cream 15g"), ("2%", "Ointment 15g")], 4.80),
        ("Ketoconazole", [("2%", "Cream 30g"), ("2%", "Shampoo 100mL")], 5.60),
        ("Terbinafine", [("1%", "Cream 15g"), ("250mg", "Tablet")], 5.20),
        ("Betamethasone Valerate", [("0.1%", "Cream 20g"), ("0.1%", "Ointment 20g")], 2.60),
        ("Mometasone Furoate", [("0.1%", "Cream 15g"), ("0.1%", "Ointment 15g")], 4.30),
        ("Hydrocortisone", [("1%", "Cream 15g"), ("100mg", "Injection")], 3.20),
        ("Permethrin", [("5%", "Lotion 60mL"), ("5%", "Cream 30g")], 3.70),
        ("Calamine", [("8%", "Soothing Lotion 100mL")], 2.40),
        ("Adapalene", [("0.1%", "Gel 15g")], 5.80),
        ("Clindamycin Phosphate", [("1%", "Topical Gel 20g")], 4.40),
    ],
    "Neurology & Psychiatry": [
        ("Levetiracetam", [("250mg", "Tablet"), ("500mg", "Tablet"), ("750mg", "Tablet"), ("100mg/mL", "Oral Solution")], 8.40),
        ("Gabapentin", [("100mg", "Capsule"), ("300mg", "Capsule"), ("600mg", "Tablet")], 6.10),
        ("Pregabalin", [("75mg", "Capsule"), ("150mg", "Capsule")], 7.50),
        ("Sodium Valproate", [("200mg", "CR Tablet"), ("500mg", "CR Tablet"), ("200mg/5mL", "Syrup")], 5.30),
        ("Carbamazepine", [("200mg", "Tablet"), ("400mg", "CR Tablet")], 3.90),
        ("Phenytoin Sodium", [("100mg", "Capsule"), ("300mg", "ER Capsule")], 3.20),
        ("Sumatriptan", [("25mg", "Tablet"), ("50mg", "Tablet"), ("100mg", "Tablet")], 7.20),
        ("Rizatriptan", [("5mg", "Tablet"), ("10mg", "ODT Tablet")], 8.10),
        ("Sertraline", [("25mg", "Tablet"), ("50mg", "Tablet"), ("100mg", "Tablet")], 4.80),
        ("Escitalopram", [("5mg", "Tablet"), ("10mg", "Tablet"), ("20mg", "Tablet")], 5.40),
        ("Amitriptyline", [("10mg", "Tablet"), ("25mg", "Tablet"), ("50mg", "Tablet")], 2.70),
        ("Betahistine", [("8mg", "Tablet"), ("16mg", "Tablet"), ("24mg", "Tablet")], 4.60),
    ],
    "Ophthalmology & ENT": [
        ("Moxifloxacin", [("0.5%", "Eye Drops 5mL")], 4.60),
        ("Ciprofloxacin", [("0.3%", "Eye/Ear Drops 10mL")], 2.40),
        ("Tobramycin", [("0.3%", "Eye Drops 5mL"), ("0.3%", "Eye Ointment 3.5g")], 3.90),
        ("Carboxymethylcellulose", [("0.5%", "Lubricant Eye Drops 10mL"), ("1%", "Gel Eye Drops 10mL")], 3.50),
        ("Timolol Maleate", [("0.5%", "Eye Drops 5mL")], 3.20),
        ("Latanoprost", [("0.005%", "Eye Drops 2.5mL")], 11.40),
        ("Olopatadine", [("0.1%", "Eye Drops 5mL"), ("0.2%", "Eye Drops 2.5mL")], 6.10),
        ("Oxymetazoline", [("0.05%", "Adult Nasal Spray 10mL"), ("0.025%", "Pediatric Drops 10mL")], 2.90),
        ("Xylometazoline", [("0.1%", "Nasal Drops 10mL"), ("0.05%", "Pediatric Nasal Drops 10mL")], 2.60),
        ("Chloramphenicol", [("0.5%", "Eye Drops 10mL"), ("1%", "Ear Drops 10mL")], 2.80),
        ("Ofloxacin", [("0.3%", "Ear Drops 5mL")], 3.40),
    ],
    "Pediatrics": [
        ("Pediatric Paracetamol", [("120mg/5mL", "Syrup 60mL"), ("100mg/mL", "Infant Drops 15mL")], 2.20),
        ("Pediatric Amoxicillin", [("125mg/5mL", "Oral Suspension 60mL"), ("250mg/5mL", "Oral Suspension 60mL")], 3.80),
        ("Pediatric Azithromycin", [("100mg/5mL", "Suspension 15mL"), ("200mg/5mL", "Suspension 30mL")], 4.60),
        ("Pediatric Cefixime", [("50mg/5mL", "Dry Syrup 30mL")], 4.90),
        ("Pediatric Ibuprofen", [("100mg/5mL", "Oral Suspension 60mL")], 2.90),
        ("Pediatric Ondansetron", [("2mg/5mL", "Oral Syrup 30mL")], 3.10),
        ("Pediatric Cetirizine", [("5mg/5mL", "Oral Solution 60mL")], 2.50),
        ("Pediatric Zinc", [("20mg/5mL", "Oral Solution 100mL")], 2.70),
        ("Pediatric Vitamin D3", [("400 IU/mL", "Infant Drops 15mL"), ("800 IU/mL", "Drops 30mL")], 4.10),
        ("Simethicone Infant", [("40mg/0.6mL", "Colic Drops 15mL")], 3.30),
        ("Saline Nasal Mist", [("0.65%", "Pediatric Spray 20mL")], 2.40),
        ("Gripe Water", [("Alcohol-Free", "Oral Liquid 150mL")], 2.60),
    ],
    "First Aid & Surgical Supplies": [
        ("Povidone-Iodine", [("5%", "Antiseptic Solution 100mL"), ("10%", "Solution 500mL"), ("5%", "Ointment 20g")], 3.40),
        ("Chlorhexidine Gluconate", [("2%", "Antiseptic Wash 100mL"), ("0.2%", "Mouthwash 150mL")], 4.10),
        ("Hydrogen Peroxide", [("3%", "Topical Solution 100mL"), ("6%", "Solution 400mL")], 1.80),
        ("Isopropyl Alcohol", [("70%", "Surgical Spirit 200mL"), ("70%", "Prep Pads Box/100")], 2.50),
        ("Sterile Gauze Swabs", [("10x10cm", "Pack of 10"), ("7.5x7.5cm", "Box of 50")], 3.20),
        ("Elastic Crepe Bandage", [("6cm x 4m", "Roll"), ("10cm x 4m", "Roll"), ("15cm x 4m", "Roll")], 2.40),
        ("Adhesive Surgical Tape", [("2.5cm x 5m", "Micropore Roll"), ("5cm x 5m", "Roll")], 2.10),
        ("Disposable Syringe with Needle", [("2mL", "Box of 100"), ("5mL", "Box of 100"), ("10mL", "Box of 50")], 6.80),
        ("IV Cannula", [("18G", "Sterile Unit"), ("20G", "Sterile Unit"), ("22G", "Sterile Unit"), ("24G", "Sterile Unit")], 1.60),
        ("Nitrile Examination Gloves", [("Medium", "Box of 100"), ("Large", "Box of 100"), ("Small", "Box of 100")], 7.90),
        ("Normal Saline 0.9%", [("100mL", "IV Bottle"), ("500mL", "IV Bottle"), ("1000mL", "IV Bottle")], 1.90),
        ("Silver Sulfadiazine", [("1%", "Burn Cream 25g"), ("1%", "Burn Cream 50g")], 4.30),
    ],
}

PACK_SIZES = ["Box of 10", "Box of 20", "Box of 30", "Pack of 15", "Unit Pack"]
CUSTOMERS = [
    "Walk-in Patient",
    "City Care Clinic",
    "St. Jude Outpatient",
    "Greenfield Health Center",
    "Rohan Verma",
    "Ananya Iyer",
    "Meera Krishnan",
    "Kiran Deshmukh",
    "Suresh Nair",
    "Priyanka Malhotra",
    "Dr. A. Sen Clinic",
    "Hope Diagnostics",
]


def build_medicine_specs():
    """Generate 500 distinct, realistic pharmacy medicine specifications."""
    specs = []
    # First pass: direct entries from CATALOG
    for cat_name, drugs in CATALOG.items():
        for drug_name, variants, base_cost in drugs:
            for strength, form in variants:
                specs.append((cat_name, f"{drug_name} {strength} {form}", base_cost))

    # Second pass: add pack-size / manufacturer-grade variants cleanly until we have 500 unique items
    idx = 0
    base_list = list(specs)
    while len(specs) < 500:
        cat_name, full_name, base_cost = base_list[idx % len(base_list)]
        pack = PACK_SIZES[(idx // len(base_list)) % len(PACK_SIZES)]
        candidate = f"{full_name} ({pack})"
        if all(s[1] != candidate for s in specs):
            specs.append((cat_name, candidate, round(base_cost * 1.15, 2)))
        else:
            specs.append((cat_name, f"{full_name} - Hospital Pack #{idx + 1}", round(base_cost * 1.25, 2)))
        idx += 1

    return specs[:500]


def seed():
    rng = random.Random(20261214)
    today = date.today()

    with app.app_context():
        db.create_all()
        # 1. Categories
        cat_map = {c.name: c for c in Category.query.all()}
        for name, desc in CATEGORIES:
            if name not in cat_map:
                c = Category(name=name, description=desc)
                db.session.add(c)
                cat_map[name] = c
        db.session.flush()

        # 2. Suppliers
        sup_map = {s.name: s for s in Supplier.query.all()}
        for name, contact, phone, email, address in SUPPLIERS:
            if name not in sup_map:
                s = Supplier(
                    name=name,
                    contact_person=contact,
                    phone=phone,
                    email=email,
                    address=address,
                )
                db.session.add(s)
                sup_map[name] = s
        db.session.flush()
        suppliers_list = list(sup_map.values())

        # 3. Medicines (up to 500 total)
        existing_meds = Medicine.query.count()
        existing_skus = {m.sku for m in Medicine.query.with_entities(Medicine.sku).all()}
        specs = build_medicine_specs()

        to_create = max(0, 500 - existing_meds)
        created_meds = []
        spec_cursor = 0
        seq = 1

        while len(created_meds) < to_create and spec_cursor < len(specs):
            cat_name, med_name, base_cost = specs[spec_cursor]
            spec_cursor += 1

            while f"MED-{seq:04d}" in existing_skus:
                seq += 1
            sku = f"MED-{seq:04d}"
            existing_skus.add(sku)
            batch_num = f"BN-{today.year}-{seq:04d}"
            seq += 1

            # Distribute realistic inventory states across the 500 items
            bucket = spec_cursor % 20
            reorder = rng.choice([10, 15, 20, 25, 30])
            if bucket == 0:
                # ~5% expired
                qty = rng.randint(4, 35)
                expiry = today - timedelta(days=rng.randint(5, 90))
            elif bucket in (1, 2):
                # ~10% expiring soon (within 30 days)
                qty = rng.randint(12, 80)
                expiry = today + timedelta(days=rng.randint(3, 28))
            elif bucket in (3, 4):
                # ~10% low stock
                qty = rng.randint(1, reorder)
                expiry = today + timedelta(days=rng.randint(90, 540))
            else:
                # ~75% healthy stock
                qty = rng.randint(reorder + 15, 260)
                expiry = today + timedelta(days=rng.randint(90, 730))

            cost = Decimal(str(round(base_cost * rng.uniform(0.85, 1.35), 2)))
            selling = (cost * Decimal(str(round(rng.uniform(1.25, 1.55), 2)))).quantize(Decimal("0.01"))
            supplier = suppliers_list[(spec_cursor + rng.randint(0, 3)) % len(suppliers_list)]

            med = Medicine(
                name=med_name,
                sku=sku,
                batch_number=batch_num,
                description=f"{cat_name} stock item supplied by {supplier.name}.",
                category_id=cat_map[cat_name].id,
                supplier_id=supplier.id,
                quantity=qty,
                reorder_level=reorder,
                expiry_date=expiry,
                cost_price=cost,
                selling_price=selling,
            )
            db.session.add(med)
            created_meds.append(med)

        db.session.flush()
        all_meds = Medicine.query.all()
        sellable_meds = [m for m in all_meds if not m.is_expired and m.quantity >= 10]

        # 4. Purchases (seed if none exist yet)
        if Purchase.query.count() == 0 and all_meds:
            for p_idx in range(1, 46):
                supplier = suppliers_list[p_idx % len(suppliers_list)]
                days_ago = 0 if p_idx <= 4 else rng.randint(1, 165)
                p_dt = datetime.now() - timedelta(days=days_ago, hours=rng.randint(0, 8), minutes=rng.randint(0, 59))
                ref = f"PO-{p_dt.strftime('%Y%m%d')}-{p_idx:04d}"
                purchase = Purchase(supplier_id=supplier.id, purchased_at=p_dt, reference=ref, total=Decimal("0.00"))
                chosen = rng.sample(all_meds, k=min(rng.randint(2, 5), len(all_meds)))
                p_total = Decimal("0.00")
                for med in chosen:
                    qty = rng.randint(15, 60)
                    unit_cost = med.cost_price
                    purchase.items.append(PurchaseItem(medicine_id=med.id, quantity=qty, unit_cost=unit_cost))
                    p_total += unit_cost * qty
                purchase.total = p_total.quantize(Decimal("0.01"))
                db.session.add(purchase)

        # 5. Sales (seed if none exist yet, across 6 months + today for charts/reports)
        if Sale.query.count() == 0 and sellable_meds:
            for s_idx in range(1, 61):
                if s_idx <= 6:
                    days_ago = 0  # Today's sales
                else:
                    # Spread across the last 6 months so the 6-month chart has bars in every month
                    month_slot = (s_idx % 6) * 28
                    days_ago = month_slot + rng.randint(1, 25)
                s_dt = datetime.now() - timedelta(days=days_ago, hours=rng.randint(0, 7), minutes=rng.randint(0, 59))
                inv = f"INV-{s_dt.strftime('%Y%m%d')}-{s_idx:04d}"
                sale = Sale(
                    sold_at=s_dt,
                    invoice_number=inv,
                    customer_name=rng.choice(CUSTOMERS),
                    total=Decimal("0.00"),
                )
                chosen = rng.sample(sellable_meds, k=min(rng.randint(1, 4), len(sellable_meds)))
                s_total = Decimal("0.00")
                for med in chosen:
                    qty = rng.randint(1, 6)
                    unit_price = med.selling_price
                    sale.items.append(SaleItem(medicine_id=med.id, quantity=qty, unit_price=unit_price))
                    s_total += unit_price * qty
                sale.total = s_total.quantize(Decimal("0.01"))
                db.session.add(sale)

        db.session.commit()

        print(
            {
                "categories": Category.query.count(),
                "suppliers": Supplier.query.count(),
                "medicines": Medicine.query.count(),
                "purchases": Purchase.query.count(),
                "sales": Sale.query.count(),
                "low_stock": sum(1 for m in Medicine.query.all() if m.is_low_stock),
                "expired": sum(1 for m in Medicine.query.all() if m.is_expired),
            }
        )


if __name__ == "__main__":
    seed()
