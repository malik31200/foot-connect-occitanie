import axios from 'axios'

const client = axios.create({
    baseURL: 'https://footconnect-occitanie.fr/api',
    timeout: 30000,
})

// Message à afficher pour une erreur
export function getErrorMessage(e, fallback = 'Une erreur est survenue.') {
    if (!e.response) return 'Erreur réseau. Vérifie ta connexion.'
    return e.response.data?.detail || fallback
}

export default client
