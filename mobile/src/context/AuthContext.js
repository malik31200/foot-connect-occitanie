import React, { createContext, useContext, useState, useEffect } from 'react'
import { AppState } from 'react-native'
import * as SecureStore from 'expo-secure-store'
import client from '../api/client'

const AuthContext = createContext(null)

// Clé de stockage dans le coffre sécurisé du téléphone
const REFRESH_KEY = 'refresh_token'

// Routes où un 401 ne veut pas dire « ticket expiré » : on ne tente pas de renouvellement
const AUTH_ROUTES = ['/auth/login/', '/auth/register/', '/auth/refresh/', '/auth/logout/']

// Un seul renouvellement à la fois (carte #53) : avec la rotation, deux renouvellements
// lancés en même temps avec la même carte mettraient la 2e sur liste noire → déconnexion.
let renewPromise = null

// Échange la carte (refresh) contre un nouveau ticket (access).
// Avec la rotation allumée, l'API renvoie aussi une nouvelle carte : on la garde à la place de l'ancienne.
async function renewTokens() {
    const refreshToken = await SecureStore.getItemAsync(REFRESH_KEY)
    if (!refreshToken) throw new Error('Aucun jeton de rafraîchissement')
    const res = await client.post('/auth/refresh/', { refresh: refreshToken })
    if (res.data.refresh) {
        await SecureStore.setItemAsync(REFRESH_KEY, res.data.refresh)
    }
    return res.data.access
}

// Point d'entrée unique : si un renouvellement est déjà en cours, on attend le même
export function renewOnce() {
    if (!renewPromise) {
        renewPromise = renewTokens().finally(() => { renewPromise = null })
    }
    return renewPromise
}

export function AuthProvider({ children }) {
    const [token, setToken] = useState(null)
    const [user, setUser] = useState(null)
    // loading = true pendant qu'on vérifie si l'utilisateur est déjà connecté
    const [loading, setLoading] = useState(true)

    // Au démarrage de l'appli : tente de se reconnecter automatiquement
    useEffect(() => {
        async function tryAutoLogin() {
            try {
                const refreshToken = await SecureStore.getItemAsync(REFRESH_KEY)
                if (refreshToken) {
                    // On a un refresh token → on demande un nouvel access token
                    const accessToken = await renewOnce()
                    setToken(accessToken)
                    // Charger le profil utilisateur
                    const meRes = await client.get('/auth/me/', {
                        headers: { Authorization: `Bearer ${accessToken}` }
                    })
                    setUser(meRes.data)
                }
            } catch {
                // Refresh token expiré ou invalide → on efface et on affiche le login
                await SecureStore.deleteItemAsync(REFRESH_KEY)
            } finally {
                setLoading(false)
            }
        }
        tryAutoLogin()
    }, [])

    // Carte #53 : sur un 401, renouveler le ticket puis rejouer la requête (une seule fois)
    useEffect(() => {
        const id = client.interceptors.response.use(
            response => response,
            async error => {
                const request = error.config
                if (error.response?.status !== 401 || !request || request._retried || AUTH_ROUTES.includes(request.url)) {
                    return Promise.reject(error)
                }
                request._retried = true
                try {
                    const accessToken = await renewOnce()
                    setToken(accessToken)
                    request.headers.Authorization = `Bearer ${accessToken}`
                    return client(request)
                } catch (renewError) {
                    // Carte refusée (expirée, sur liste noire) → retour à la connexion.
                    // Sans réseau, on ne déconnecte pas : l'utilisateur réessaiera.
                    if (renewError.response?.status === 401) await clearSession()
                    return Promise.reject(error)
                }
            }
        )
        return () => client.interceptors.response.eject(id)
    }, [])

    // Carte #53 : au retour de l'arrière-plan, renouveler le ticket (il a pu expirer pendant la nuit)
    useEffect(() => {
        const subscription = AppState.addEventListener('change', state => {
            if (state !== 'active') return
            renewOnce()
                .then(setToken)
                .catch(e => { if (e.response?.status === 401) clearSession() })
        })
        return () => subscription.remove()
    }, [])

    // Appelé après un login réussi — sauvegarde le refresh token sur l'appareil
    async function login(accessToken, refreshToken, userData) {
        setToken(accessToken)
        if (userData) setUser(userData)
        if (refreshToken) {
            await SecureStore.setItemAsync(REFRESH_KEY, refreshToken)
        }
    }

    // Efface la session du téléphone (sans prévenir le serveur)
    async function clearSession() {
        setToken(null)
        setUser(null)
        await SecureStore.deleteItemAsync(REFRESH_KEY)
    }

    // « Se déconnecter » : le serveur met la carte sur liste noire (carte #53), puis on efface tout.
    // On n'attend pas la réponse : sans réseau, l'utilisateur doit quand même pouvoir se déconnecter.
    async function logout() {
        const refreshToken = await SecureStore.getItemAsync(REFRESH_KEY)
        if (refreshToken) {
            client.post('/auth/logout/', { refresh: refreshToken }).catch(() => {})
        }
        await clearSession()
    }

    // Appelé après une vérification réussie : le profil en mémoire passe à « vérifié »
    function markEmailVerified() {
        setUser(current => current ? { ...current, email_verified: true } : current)
    }

    return (
        <AuthContext.Provider value={{ token, user, login, logout, loading, markEmailVerified }}>
            {children}
        </AuthContext.Provider>
    )
}

export function useAuth() {
    return useContext(AuthContext)
}
