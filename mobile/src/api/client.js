import axios from 'axios'

// Adresse de l'API : la production par défaut.
// Pour tester contre un Django local, définir EXPO_PUBLIC_API_URL dans mobile/.env (fichier non versionné).
export const API_URL = process.env.EXPO_PUBLIC_API_URL || 'https://footconnect-occitanie.fr/api'

const client = axios.create({
    baseURL: API_URL,
    timeout: 30000,
})

// Message à afficher pour une erreur
export function getErrorMessage(e, fallback = 'Une erreur est survenue.') {
    if (!e.response) return 'Erreur réseau. Vérifie ta connexion.'
    return e.response.data?.detail || fallback
}

// Vrai si l'API refuse l'action parce que l'email n'est pas vérifié (carte #77)
export function isEmailNotVerified(e) {
    return e.response?.status === 403 && e.response.data?.code === 'EMAIL_NOT_VERIFIED'
}

export default client
