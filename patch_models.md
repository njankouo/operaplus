# models.py — 3 modifications (faille C1)

## 1. En haut de models.py, avec les autres imports
from .calcul_sur import evaluer, nombre, FormuleRefusee

## 2. Classe Entities, méthode values() — champs calculés
AVANT :
            for t in self.m_type_entity.calculates_field():
                functi = self.m_type_entity.get_calculate_funct()[str(t)]
                for i in range(t):
                    functi = functi.replace("A"+str(i),"int(tmp["+str(i)+"])")
                tmp[(t-1)] = eval(functi)

APRÈS :
            for t in self.m_type_entity.calculates_field():
                functi = self.m_type_entity.get_calculate_funct()[str(t)]
                try:
                    variables = {}
                    for i in range(t):                  # A0, A1… comme avant (les cases vides sont ignorées)
                        try:
                            variables[f"A{i}"] = nombre(tmp[i])
                        except (ValueError, IndexError, TypeError):
                            pass
                    tmp[(t-1)] = evaluer(functi, variables)
                except (FormuleRefusee, ValueError, ZeroDivisionError, IndexError, TypeError, OverflowError):
                    tmp[(t-1)] = ''          # champ vide ou formule invalide : la page s'affiche quand même

## 3. Classe des indicateurs, méthode actu_value() -> evaluate() — formules d'indicateurs
AVANT :
                try:
                    tmp = eval(expression2)
                    result.append(tmp)
                except:
                    result.append(-1)#expression2

APRÈS :
                try:
                    tmp = evaluer(expression2, fonctions={'avg': avg, 'product': product, 'variance': variance,
                                                          'e_type': e_type, 'is_null': is_null})
                    result.append(tmp)
                except Exception:
                    result.append(-1)#expression2
