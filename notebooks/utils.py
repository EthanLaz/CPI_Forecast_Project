import pandas as pd
import numpy as np
from fredapi import Fred
import os
import time
import matplotlib.pyplot as plt
from dotenv import load_dotenv
import requests


load_dotenv()

fred = Fred(api_key=os.getenv('FRED_API_KEY'))


# --- CONFIGURATION ---
API_KEY = os.getenv('FRED_API_KEY') 

class FRED_CPI_Exporter:
    def __init__(self, api_key):
        self.api_key = api_key
        self.base_url = "https://api.stlouisfed.org/fred"
        self.items_df = None 

    def fetch_data(self):
        """Récupère les données via l'API (Pagination + Filtres)"""
        print("Récupération du catalogue CPI officiel (Release 10)...")
        
        url = f"{self.base_url}/release/series"
        all_results = []
        offset = 0
        limit = 1000 
        
        while True:
            params = {
                'api_key': self.api_key, 'file_type': 'json',
                'release_id': 10, 'limit': limit, 'offset': offset
            }
            try:
                response = requests.get(url, params=params)
                response.raise_for_status()
                batch = response.json().get('seriess', [])
                if not batch: break
                
                all_results.extend(batch)
                print(f"   -> {len(all_results)} séries chargées...")
                
                if len(batch) < limit: break
                offset += limit
                time.sleep(0.2)
            except Exception as e:
                print(f"Erreur : {e}")
                break
        
        # Transformation et Filtrage
        df = pd.DataFrame(all_results)
        
        # Filtre : National (CUSR0000) + Mensuel (M) + Ajusté (SA)
        mask = (
            df['id'].str.startswith('CUSR0000') & 
            (df['seasonal_adjustment_short'] == 'SA') & 
            (df['frequency_short'] == 'M')
        )
        
        self.items_df = df[mask].copy()
        
        # Nettoyage du nom pour qu'il soit propre dans le CSV
        self.items_df['clean_title'] = self.items_df['title'].str.replace(
            'Consumer Price Index for All Urban Consumers: ', ''
        ).str.replace(' in U.S. City Average', '')
        
        return self.items_df

    def create_csv_file(self, filename="liste_items_cpi.csv"):
        """
        Crée le fichier CSV demandé avec deux colonnes : Code et Nom.
        """
        # 1. Vérifier si on a les données, sinon on les télécharge
        if self.items_df is None:
            self.fetch_data()
            
        if self.items_df is None or self.items_df.empty:
            print("Erreur : Aucune donnée à sauvegarder.")
            return

        # 2. Sélection et renommage des colonnes
        # On ne garde que les deux colonnes demandées
        export_df = self.items_df[['id', 'clean_title']].copy()
        export_df.columns = ['Code', 'Nom_Item']

        # 3. Sauvegarde en CSV
        # index=False : pour ne pas avoir une colonne 0,1,2 inutile
        # encoding='utf-8-sig' : INDISPENSABLE pour qu'Excel lise bien les accents
        try:
            export_df.to_csv(filename, index=False, encoding='utf-8-sig', sep=';')
            print(f"\n✅ Fichier créé avec succès : {filename}")
            print(f"   Nombre d'items : {len(export_df)}")
            print(f"   Emplacement : {os.path.abspath(filename)}")
        except Exception as e:
            print(f"Erreur lors de l'écriture du fichier : {e}")



# Création d'une classe FRED_CPI
class FRED_CPI_Manager:
    def __init__(self, api_key):
        self.api_key = api_key
        self.base_url = "https://api.stlouisfed.org/fred"
        self.items_df = None

    def fetch_all_cpi_items(self):
        # Récupère toutes les séries du rapport CPI Release 10
        print("Récupération du sommaire officiel CPI (Release 10)")

        url = f"{self.base_url}/release/series"
        all_results = []
        offset = 0
        limit = 1000 # Pour ne pas se faire ban par FRED

        while True:
            params = {
                'api_key': self.api_key,
                'file_type': 'json',
                'release_id': 10, # Id du rapport du CPI
                'limit': limit,
                'offset': offset
            }
        
            try:
                response = requests.get(url, params=params)
                response.raise_for_status()
                data = response.json()

                series_batch = data.get('seriess', [])
                if not series_batch:
                    break # Plus de résultats => on arrête

                all_results.extend(series_batch)
                print(f" -> Récupéré {len(series_batch)} séries (Total: {len(all_results)}) ...")

                if len(series_batch) < limit:
                    break # Dernière page

                offset += limit
                time.sleep(0.2)

            except Exception as e:
                print(f"Erreur de la récupération : {e}")

        # Transformation de la DataFrame
        df = pd.DataFrame(all_results)

        # Filtrage : on garde le coeur du CPI
        # 1. CUSR0000 : Moyenne Nationale
        # 2. SA : Seasonally Adjusted
        # 3. M : Monthly

        mask = (
            df['id'].str.startswith('CUSR0000') &
            (df['seasonal_adjustment_short'] == 'SA') &
            (df['frequency_short'] == 'M')
        )

        self.items_df = df[mask].copy()

        # On nettoie les titres pour la lecture
        self.items_df['clean_title'] = self.items_df['title'].str.replace('Consumer Price Index for All Urban Consumers: ', '').str.replace(' in U.S. City Average', '')

        print(f"\nSuccès final ! {len(self.items_df)} items pertinents identifiés (sur {len(df)} séries totales)")
        return self.items_df[['id', 'clean_title']]
    
    def plot_item(self, search_text):
        """Affiche le graphique d'un item en recherchant par le nom"""
        if self.items_df is None:
            print("Erreur Lancez d'abord fetch_all_cpi_items()")
            return
        
        mask = self.items_df['clean_title'].str.contains(search_text, case=False, na=False)
        result = self.items_df[mask]

        if result.empty:
            print(f"Aucun item trouvé pour '{search_text}'")
            return
        
        series_id = result.iloc[0]['id']
        title = result.iloc[0]['clean_title']

        print(f"Téléchargement : {title} ({series_id})")

        # Récupération des données :
        obs_url = f"{self.base_url}/series/observations"
        obs_params = {
            'api_key': self.api_key,
            'file_type': 'json',
            'series_id': series_id,
            'observation_start': '2005-01-01'
        }

        try:
            r = requests.get(obs_url, params=obs_params)
            r.raise_for_status()
            data = pd.DataFrame(r.json()['observations'])

            # Conversion des types
            data['date'] = pd.to_datetime(data['date'])
            data['value'] = pd.to_numeric(data['value'], errors='coerce')
            data = data.dropna().set_index('date')

            # Graphique
            plt.figure(figsize=(10, 5))
            plt.plot(data['value'], label=title, color = 'red')
            plt.title(f'Historique : {title}', fontsize=12, fontweight='bold')
            plt.ylabel("Niveau de l'indice")
            plt.grid(True, alpha=.3)
            plt.legend()
            plt.show()

        except Exception as e:
            print(f"Impossible de récupérer les données : {e}")

""" Fonction suivante : Pour générer un fichier csv avec les données de tous les items pour une année donnée"""
def generate_cpi_yearly_matrix(api_key, year, item_list_filename, input_dir, output_dir):
    """
    Crée un CSV avec les valeurs et les variations mensuelles pour toutes les items d'une année du catalogue
    """
    fred = Fred(api_key)

    # On charge la liste des codes à récupérer
    input_path = os.path.join(input_dir, item_list_filename)

    if not os.path.exists(input_path):
        print(f"Erreur: le fichier {input_path} est introuvable.")

    df_items = pd.read_csv((input_path), sep=';')
    codes = df_items['Code'].tolist()

    # On définit la période, en prenant un mois avant pour calculer la variation mensuelle
    start_date = f"{year-1}-12-01"
    end_date = f"{year}-12-31"

    all_data = {}
    print(f"Extraction des données pour l'année {year} ({len(codes)} séries) ...")

    for code in codes:
        try:
            # Récupération de la série
            s = fred.get_series(code, observation_start = start_date, observation_end=end_date)

            if not s.empty:
                # On calcule la variation mensuelle en % : (V_actuelle - V_prec)/V_prec * 100
                pct_change = s.pct_change()*100

                # On stocke les 2 informations
                all_data[f"{code}_Val"] = s
                all_data[f"{code}_Var%"] = pct_change

            time.sleep(0.6) # Pour éviter le ban de l'API Fred
        except Exception as e:
            print(f"Erreur sur {code}: {e}")

    
    # Assemblage de la matrice
    final_df = pd.DataFrame(all_data)

    # Nettoyage : On ne garde que les lignes de l'année demandée
    # (On supprime le mois de décembre qui a servi au calcul du pctage)
    final_df = final_df[final_df.index.year == year]

    # On crée le dossier s'il n'existe pas
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"Dossier créé : {output_dir}")

    # Exportation
    output_filename = f"CPI_Full_Data_{year}.csv"
    output_path = os.path.join(output_dir, output_filename)
    final_df.to_csv(output_path, sep=';', encoding='utf-8-sig')

    print(f"\n Terminé ! Fichier créee : {output_path}")
    print(f"Dimensions : {final_df.shape[0]} mois x {final_df.shape[1]} colonnes")
    
    return final_df


""" Fonction suivante : Pour vérifier la cohérence entre les données locales et les donneés de l'API Fred """
# Test de cohérence

def verify_data_consistency(api_key, item_name, year, catalogue_path, data_dir):
    """ Compare les données de l'API avec le fichier CSV local pour un item"""

    fred = Fred(api_key)

    # Associer le code au label
    df_cat = pd.read_csv(catalogue_path, sep=';')
    row = df_cat[df_cat['Nom_Item'].str.contains(item_name, case=False, na=False)]

    if row.empty:
        print(f"Item {item_name} non trouvé dans le catalogue.")
        return
    
    code = row.iloc[0]['Code']
    print(f"Vérification pour : {item_name} (Code : {code})")

    # Récupération de la source de l'API
    start_date = f"{year}-01-01"
    end_date = f"{year}-12-31"
    series_api = fred.get_series(code, observation_start=start_date, observation_end=end_date)

    # Récupération de la source locale
    file_path = os.path.join(data_dir, f"CPI_Full_Data_{year}.csv")
    if not os.path.exists(file_path):
        print(f"Le fichier local {file_path} n'existe pas.")
        return
    
    df_local = pd.read_csv(file_path, sep=';', index_col=0, parse_dates=True)
    col_name = f"{code}_Val"

    if col_name not in df_local.columns:
        print(f"La colonne {col_name} est absente du fichier csv.")
        return
    
    series_local = df_local[col_name]

    # Comparaison visuelle

    plt.figure(figsize=(10, 5))
    plt.plot(series_api.index, series_api.values, 'o-', label="Source API", alpha=0.5, color='blue')
    plt.plot(series_local.index, series_local.values, 'x-', label="Sources locales", alpha=0.5, color='green')
    
    plt.title(f"Test de cohérence {year} : {item_name}")
    plt.legend()
    plt.grid(True, alpha=.3)
    plt.show()


""" Fonctions utilisées dans le notebook extraction_poids"""
def create_weights_dict(file_path):
    """On crée un dictionnaire avec les poids pour chaque item, issu du document téléchargé sur le site du BLS"""

    # 1. On charge le fichier et on skippe les premières lignes inutiles

    df = pd.read_excel(file_path, skiprows=3, engine='openpyxl')

    # On renomme les colonnes pour plus de clarté
    df.columns = ['Indent_Level', 'Item_Name', 'CPI_U', 'CPI_W']

    # 2. On nettoie en supprimant les lignes vides (nom item ou indentation)
    df = df.dropna(subset=['Indent_Level', 'Item_Name'])

    weights_dict = {}

    # 3. On construit le dictionnaire
    for _, row in df.iterrows():
        try:
            # On nettoie le nom
            name = str(row['Item_Name']).strip()

            # On convertit le niveau et le poids en format numérique
            indent = int(row['Indent_Level'])
            weight = float(row['CPI_U'])

            weights_dict[name] = {
                'indent': indent,
                'weight': weight
            }

        except (ValueError, TypeError):
            # On ignore les lignes de sous-totaux ou de textes non numériques
            continue

    return weights_dict

# ------------------------------------------------------------------------------------
def get_full_item_metadata(fred_label_or_code, ref_df, cu_item_path, weight_dict):
    """
    Relie un item FRED au label officiel BLS et à ses poids/indentations
    """

    # Etape 1 : trouver le Series ID dans le doc de référence
    row_ref = ref_df[(ref_df['Code'] == fred_label_or_code) |
                     (ref_df['Nom_Item'] == fred_label_or_code)]
    
    if row_ref.empty:
        return "Item non trouvé dans le catalogue de référence."

    series_id = row_ref.iloc[0]['Code']

    # On extrait l'Item Code: les caractères après R000
    item_code_api = series_id.split('R0000')[-1]
    print(f"Suffixe détecté: {item_code_api}")

    # Etape 2 : lire le document cu.item pour avoir le vrai label du BLS
    # Ce fichier est séparé par des tabulations (\t)
    df_cu = pd.read_csv(cu_item_path, sep='\t')
    # On nettoie les espaces dans les noms des colonnes.
    df_cu.columns = [c.strip() for c in df_cu.columns]

    # On cherche la ligne correspondante à l'item_code
    row_bls = df_cu[df_cu['item_code'] == item_code_api]

    if row_bls.empty:
        return f"Code item {item_code_api} non trouvé dans cu.item"

    official_bls_name = row_bls.iloc[0]['item_name'].strip()

    # Etape 3 : Relier au dictionnaire de poids
    # On cherche le nom officiel dans le dico
    metadata = weight_dict.get(official_bls_name)

    if not metadata:
        # Tentative de secours : recherche floue si le nom diffère de quelques espaces
        return {
            "API_Code": series_id,
            "Official_Name": official_bls_name,
            "Warning": "Poids non trouvés dans le dictionnaire (nom légèrement différent)"
        }

    return {
        "API_Code": series_id,
        "Official_Name": official_bls_name,
        "Indent": metadata['indent'],
        "Weight": metadata['weight']
    }

# ------------------------------------------------------------------------------------------------------
def analyze_indentation_distribution(weights_dict, reference_df, cu_item_path):
    """
    Compare la répartition des indentations entre le dico BLS et le catalogue de référence FRED
    """
    # 1. Analyse du dictionnaire des poids (BLS)
    print("--- REPARTITION DANS LE DOCUMENT DES POIDS (BLS)---")
    bls_counts = {}
    for item in weights_dict.values():
        indent = item['indent']
        bls_counts[indent] = bls_counts.get(indent, 0) + 1

    for indent in sorted(bls_counts.keys()):
        print(f"Indentation {indent}: {bls_counts[indent]} items")

    # 2. Analyse du catalogue de Référence (Fred)
    # On doit d'abord trouver l'indentation via cu.item

    print("\n--- REPARATITION DANS LE CATAGLOGUE DE REFERENCE (FRED) ---")

    # Lecture de cu.item
    df_cu = pd.read_csv(cu_item_path, sep='\t')
    df_cu.columns = [c.strip() for c in df_cu.columns]

    fred_indent_counts = {}
    items_not_found = 0

    for _, row in reference_df.iterrows():
        # Extraction de l'item code depuis le Series ID
        series_id = row['Code']
        item_code_api = series_id.split('R0000')[-1]

        # On cherche le nom officiel dans cu.item
        match_cu = df_cu[df_cu['item_code'] == item_code_api]

        if not match_cu.empty:
            official_name = match_cu.iloc[0]['item_name'].strip()
            # On cherche l'indentation dans le dico des poids
            metadata = weights_dict.get(official_name)

            if metadata:
                indent = metadata['indent']
                fred_indent_counts[indent] = fred_indent_counts.get(indent, 0) +1
            else:
                items_not_found += 1
        else:
            items_not_found += 1

    for indent in sorted(fred_indent_counts.keys()):
        print(f"Indentation {indent}: {fred_indent_counts[indent]} items")

    print(f"\nItems FRED non réconciliés : {items_not_found}")

# ------------------------------------------------------------------------------------------------
"""
Fonction importante, qui crée un dictionnaire propre avec toutes les infos nécessaires
"""
def create_master_fred_dict(reference_df, weights_dict, cu_item_path):
    """
    Crée un dictionnaire global : 
    Catalogue FRED + cu.item + weights_dict
    """
    # 1. Charger le fichier cu.item (séparateur tabulation par défaut pour le BLS)
    df_cu_item = pd.read_csv(cu_item_path, sep='\t')
    
    # Correction ici : .str.lower() et non .lower()
    df_cu_item['item_name_clean'] = df_cu_item['item_name'].str.strip().str.lower()
    
    # 2. Préparer le dictionnaire de poids (Nom nettoyé -> Meta)
    clean_weights = {
        str(name).strip().lower(): meta 
        for name, meta in weights_dict.items()
    }
    
    master_dict = {}
    
    # 3. Parcourir ton catalogue (Colonnes: Code, Nom_Item)
    for _, row in reference_df.iterrows():
        fred_code = str(row['Code'])
        fred_name = str(row['Nom_Item'])
        
        # Extraction du code court (ex: SA0)
        item_id_short = fred_code.split('R0000')[-1] if 'R0000' in fred_code else fred_code
        # Nettoyage au cas où il resterait des espaces
        item_id_short = item_id_short.strip()

        # A. Chercher le nom officiel via le code court dans cu.item
        match_cu = df_cu_item[df_cu_item['item_code'] == item_id_short]
        
        if not match_cu.empty:
            official_name = match_cu.iloc[0]['item_name']
            official_name_clean = str(official_name).strip().lower()
            
            # B. Chercher le poids et l'indentation via le nom officiel
            if official_name_clean in clean_weights:
                meta = clean_weights[official_name_clean]
                
                master_dict[fred_code] = {
                    'code': fred_code,
                    'label_fred': fred_name,
                    'label_officiel': official_name,
                    'indent': meta.get('indent'),
                    'weight': meta.get('weight')
                }

    print(f"✅ Master Dictionary créé avec {len(master_dict)} items.")
    return master_dict