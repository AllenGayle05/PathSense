import { motion } from 'framer-motion'

export default function StatusCard({ title, status, icon: Icon, description, delay = 0 }) {
  // Determine border color and text color based on status
  const getStatusStyles = (statusValue) => {
    switch (statusValue) {
      // Backend states
      case 'Backend Online':
        return { border: 'border-green-500', text: 'text-green-400', iconColor: 'text-green-400', glow: 'rgba(34, 197, 94, 0.2)' }
      case 'Idle':
        return { border: 'border-blue-500', text: 'text-blue-400', iconColor: 'text-blue-400', glow: 'rgba(59, 130, 246, 0.2)' }
      case 'Processing':
        return { border: 'border-yellow-400', text: 'text-yellow-400', iconColor: 'text-yellow-400', glow: 'rgba(250, 204, 21, 0.2)' }
      case 'Completed':
        return { border: 'border-green-500', text: 'text-green-400', iconColor: 'text-green-400', glow: 'rgba(34, 197, 94, 0.2)' }
      case 'Error':
        return { border: 'border-red-500', text: 'text-red-400', iconColor: 'text-red-400', glow: 'rgba(239, 68, 68, 0.2)' }
      case 'Backend not reachable':
        return { border: 'border-red-500', text: 'text-red-400', iconColor: 'text-red-400', glow: 'rgba(239, 68, 68, 0.2)' }
      
      // Audio states
      case 'Audio Active':
        return { border: 'border-green-500', text: 'text-green-400', iconColor: 'text-green-400', glow: 'rgba(34, 197, 94, 0.2)' }
      case 'Standby':
        return { border: 'border-gray-500', text: 'text-gray-400', iconColor: 'text-gray-400', glow: 'rgba(156, 163, 175, 0.2)' }
      case 'Disabled':
        return { border: 'border-red-500', text: 'text-red-400', iconColor: 'text-red-400', glow: 'rgba(239, 68, 68, 0.2)' }
      
      // Detection Engine states
      case 'Ready':
        return { border: 'border-blue-500', text: 'text-blue-400', iconColor: 'text-blue-400', glow: 'rgba(59, 130, 246, 0.2)' }
      case 'Active':
        return { border: 'border-green-500', text: 'text-green-400', iconColor: 'text-green-400', glow: 'rgba(34, 197, 94, 0.2)' }
      
      // Legacy states
      case 'Running':
        return { border: 'border-green-500', text: 'text-green-400', iconColor: 'text-green-400', glow: 'rgba(34, 197, 94, 0.2)' }
      case 'Stopped':
        return { border: 'border-red-500', text: 'text-red-400', iconColor: 'text-red-400', glow: 'rgba(239, 68, 68, 0.2)' }
      case 'Enabled':
        return { border: 'border-green-500', text: 'text-green-400', iconColor: 'text-green-400', glow: 'rgba(34, 197, 94, 0.2)' }
      case 'Loaded':
        return { border: 'border-blue-500', text: 'text-blue-400', iconColor: 'text-blue-400', glow: 'rgba(59, 130, 246, 0.2)' }
      case 'Available':
        return { border: 'border-yellow-400', text: 'text-yellow-400', iconColor: 'text-yellow-400', glow: 'rgba(250, 204, 21, 0.2)' }
      
      // Unknown/default
      case 'Unknown':
      default:
        return { border: 'border-gray-500', text: 'text-gray-400', iconColor: 'text-gray-400', glow: 'rgba(156, 163, 175, 0.2)' }
    }
  }

  const styles = getStatusStyles(status)

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay, ease: "easeOut" }}
      whileHover={{ 
        scale: 1.03,
        boxShadow: `0 20px 40px ${styles.glow}, 0 8px 16px rgba(0, 0, 0, 0.3)`
      }}
      className={`bg-[#0f172a] ${styles.border} border-l-4 rounded-lg p-8 transition-all duration-300 ease-out`}
    >
      <div className="flex items-start gap-4">
        <motion.div 
          className={`${styles.iconColor}`}
          whileHover={{ scale: 1.1, rotate: 5 }}
          transition={{ type: "spring", stiffness: 400, damping: 10 }}
        >
          {Icon && <Icon size={40} />}
        </motion.div>
        <div className="flex-1">
          <h3 className="font-bold text-lg text-gray-200">{title}</h3>
          <motion.p 
            className={`font-bold text-2xl ${styles.text} mt-2`}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: delay + 0.2 }}
          >
            {status}
          </motion.p>
          {description && <p className="text-gray-300 text-sm mt-2">{description}</p>}
        </div>
      </div>
    </motion.div>
  )
}
